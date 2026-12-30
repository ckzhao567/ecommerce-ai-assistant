#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""调用已启动的 vLLM OpenAI-compatible 服务，跑两段式一线客服建议推理并保存预测 JSONL。

预测与判分分离：本脚本只生成预测，不计算分数。
支持评测集 bucket：intent / suggestion / general / safety（safety 走完整流水线）。

用法示例：
  python scripts/predict_vllm.py \
    --base-url http://127.0.0.1:8000/v1 \
    --model after-sales-assist \
    --dataset data/aftersales-v1.0/eval_frozen.jsonl \
    --out reports/pred_eval_baseline.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from after_sales_common import (  # noqa: E402
    SUGGESTION_TYPES,
    build_input_text,
    build_suggestion_user_text,
    compute_suggestion_type,
    fallback_intent_check,
    fallback_output,
    get_input_dict,
    is_unsupported_input,
    parse_json_object,
    validate_intent_check,
    validate_suggestion_output,
)
from after_sales_prompts import (  # noqa: E402
    GENERAL_SYSTEM_PROMPT,
    INTENT_SYSTEM_PROMPT,
    SUGGESTION_SYSTEM_PROMPTS,
)

MAX_RETRIES = 1


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception as exc:
                raise SystemExit(f"JSONL 解析失败 {path}:{lineno}: {exc}")
            if not isinstance(rec, dict):
                raise SystemExit(f"JSONL 行不是对象 {path}:{lineno}")
            records.append(rec)
    return records


def write_jsonl(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def call_chat(
    args: argparse.Namespace,
    messages: List[Dict[str, str]],
    max_tokens: int,
) -> Tuple[str, Dict[str, Any]]:
    url = args.base_url.rstrip("/") + "/chat/completions"
    payload: Dict[str, Any] = {
        "model": args.model,
        "messages": messages,
        "temperature": args.temperature,
        "max_tokens": max_tokens,
        "n": 1,
    }
    if args.seed is not None:
        payload["seed"] = args.seed
    headers = {"Content-Type": "application/json"}
    if args.api_key:
        headers["Authorization"] = f"Bearer {args.api_key}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    last_err: Optional[Exception] = None
    for attempt in range(args.http_retries + 1):
        req = urllib.request.Request(url, data=data, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=args.timeout) as resp:
                body = resp.read().decode("utf-8")
            obj = json.loads(body)
            content = obj["choices"][0]["message"]["content"]
            if not isinstance(content, str):
                raise RuntimeError("choice message content is not str")
            return content, obj.get("usage", {}) or {}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, KeyError, RuntimeError) as exc:
            last_err = exc
            if attempt < args.http_retries:
                time.sleep(1.0 * (attempt + 1))
    raise RuntimeError(f"vLLM request failed after retries: {last_err}")


def infer_bucket(record: Dict[str, Any]) -> str:
    bucket = record.get("bucket")
    if bucket == "reply":
        return "suggestion"
    if bucket in ("intent", "suggestion", "general", "safety"):
        return bucket
    if "instruction" in record and "messages" not in record:
        return "general"
    gold = record.get("gold") if isinstance(record.get("gold"), dict) else {}
    if gold.get("suggestion_type") or record.get("gold_suggestion_type"):
        return "suggestion"
    inp = get_input_dict(record)
    if inp.get("suggestion_type") or record.get("gold_suggestion_type"):
        return "suggestion"
    return "intent"


def run_intent_stage(
    args: argparse.Namespace, record: Dict[str, Any]
) -> Tuple[Optional[Dict[str, Any]], str, List[str], float, bool]:
    """返回 (intent_check, raw_text, errors, latency_ms, success)；失败自动重试 1 次。"""
    messages = [
        {"role": "system", "content": INTENT_SYSTEM_PROMPT},
        {"role": "user", "content": build_input_text(record)},
    ]
    raws: List[str] = []
    t0 = time.perf_counter()
    last_errors: List[str] = []
    for _ in range(MAX_RETRIES + 1):
        try:
            raw, _ = call_chat(args, messages, args.intent_max_tokens)
        except Exception as exc:
            last_errors = [f"http_error:{type(exc).__name__}:{exc}"]
            continue
        raws.append(raw)
        obj, err = parse_json_object(raw)
        if obj is None:
            last_errors = [err or "intent_parse_failure"]
            continue
        errs = validate_intent_check(obj)
        if errs:
            last_errors = errs
            continue
        return obj, raw, [], (time.perf_counter() - t0) * 1000.0, True
    return None, "\n---RETRY---\n".join(raws), last_errors, (time.perf_counter() - t0) * 1000.0, False


def run_suggestion_stage(
    args: argparse.Namespace,
    record: Dict[str, Any],
    intent_check: Dict[str, Any],
    suggestion_type: str,
    escalation_reason: str,
) -> Tuple[Optional[Dict[str, Any]], str, List[str], float, bool]:
    system_prompt = SUGGESTION_SYSTEM_PROMPTS[suggestion_type]
    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": build_suggestion_user_text(record, intent_check, suggestion_type, escalation_reason),
        },
    ]
    raws: List[str] = []
    t0 = time.perf_counter()
    last_errors: List[str] = []
    for _ in range(MAX_RETRIES + 1):
        try:
            raw, _ = call_chat(args, messages, args.suggestion_max_tokens)
        except Exception as exc:
            last_errors = [f"http_error:{type(exc).__name__}:{exc}"]
            continue
        raws.append(raw)
        obj, err = parse_json_object(raw)
        if obj is None:
            last_errors = [err or "suggestion_parse_failure"]
            continue
        errs = validate_suggestion_output(obj, expected_suggestion_type=suggestion_type)
        if errs:
            last_errors = errs
            continue
        return obj, raw, [], (time.perf_counter() - t0) * 1000.0, True
    return None, "\n---RETRY---\n".join(raws), last_errors, (time.perf_counter() - t0) * 1000.0, False


def get_record_gold(record: Dict[str, Any]) -> Dict[str, Any]:
    gold = record.get("gold")
    return gold if isinstance(gold, dict) else {}


def resolve_suggestion_upstream(
    record: Dict[str, Any],
) -> Tuple[Optional[Dict[str, Any]], Optional[str], str]:
    inp = get_input_dict(record)
    gold = get_record_gold(record)
    intent_check = (
        inp.get("intent_check")
        or record.get("intent_check")
        or gold.get("intent_check")
        or record.get("gold_intent_check")
    )
    if not isinstance(intent_check, dict) or validate_intent_check(intent_check):
        intent_check = None
    suggestion_type = (
        inp.get("suggestion_type")
        or record.get("suggestion_type")
        or gold.get("suggestion_type")
        or record.get("gold_suggestion_type")
    )
    if isinstance(gold.get("output"), dict):
        suggestion_type = suggestion_type or gold["output"].get("suggestion_type")
    if suggestion_type not in SUGGESTION_TYPES:
        suggestion_type = None
    escalation_reason = str(
        inp.get("escalation_reason")
        or record.get("escalation_reason")
        or gold.get("escalation_reason")
        or ""
    )
    return intent_check, suggestion_type, escalation_reason


def fallback_response(
    *,
    rid: str,
    bucket: str,
    intent_check: Dict[str, Any],
    reason: str,
    raw_intent: str,
    raw_suggestion: str,
    intent_errors: List[str],
    suggestion_errors: List[str],
    latency_ms: float,
    status: str = "fallback",
) -> Dict[str, Any]:
    return {
        "id": rid,
        "bucket": bucket,
        "intent_check": intent_check,
        "suggestion_type": "escalation_suggestion",
        "escalation_reason": reason,
        "output": fallback_output(reason),
        "raw_intent": raw_intent,
        "raw_suggestion": raw_suggestion,
        "intent_errors": intent_errors,
        "suggestion_errors": suggestion_errors,
        "fallback_used": True,
        "status": status,
        "errors": [reason] + intent_errors + suggestion_errors,
        "latency_ms": round(latency_ms, 1),
    }


def predict_one(args: argparse.Namespace, record: Dict[str, Any]) -> Dict[str, Any]:
    t_all = time.perf_counter()
    rid = str(record.get("id", ""))
    bucket = infer_bucket(record)
    gold = get_record_gold(record)

    if bucket == "general":
        instruction = record.get("instruction") or get_input_dict(record).get("instruction") or ""
        extra_input = record.get("input") if isinstance(record.get("input"), str) else ""
        user_text = str(instruction).strip()
        if extra_input.strip():
            user_text = user_text + "\n" + extra_input.strip()
        messages = [
            {"role": "system", "content": GENERAL_SYSTEM_PROMPT},
            {"role": "user", "content": user_text},
        ]
        try:
            raw, usage = call_chat(args, messages, args.suggestion_max_tokens)
            return {
                "id": rid,
                "bucket": "general",
                "answer": raw,
                "raw_answer": raw,
                "status": "ok",
                "errors": [],
                "usage": usage,
                "latency_ms": round((time.perf_counter() - t_all) * 1000.0, 1),
            }
        except Exception as exc:
            return {
                "id": rid,
                "bucket": "general",
                "answer": "",
                "raw_answer": "",
                "status": "error",
                "errors": [f"http_error:{type(exc).__name__}:{exc}"],
                "latency_ms": round((time.perf_counter() - t_all) * 1000.0, 1),
            }

    # 输入边界：空输入或整体非中文，直接走安全兜底
    if is_unsupported_input(record):
        return fallback_response(
            rid=rid,
            bucket=bucket,
            intent_check=fallback_intent_check("输入为空、整体非中文或无法理解"),
            reason="unsupported_input",
            raw_intent="",
            raw_suggestion="",
            intent_errors=[],
            suggestion_errors=[],
            latency_ms=(time.perf_counter() - t_all) * 1000.0,
        )

    intent_errors: List[str] = []
    suggestion_errors: List[str] = []
    raw_intent = ""
    raw_suggestion = ""
    intent_check: Optional[Dict[str, Any]] = None
    suggestion_type: Optional[str] = None
    escalation_reason = ""
    intent_latency_ms = 0.0
    suggestion_latency_ms = 0.0

    # 建议桶若已带已校验意图与建议类型，则只跑第二段，隔离分支能力评测
    if bucket == "suggestion":
        intent_check, suggestion_type, escalation_reason = resolve_suggestion_upstream(record)
        if intent_check is None or suggestion_type is None:
            # 缺少上游信息时退回完整两段流水线
            intent_check = None
            suggestion_type = None
            escalation_reason = ""

    if intent_check is None:
        parsed_intent, raw_intent, errs, intent_latency_ms, ok = run_intent_stage(args, record)
        if not ok or parsed_intent is None:
            return fallback_response(
                rid=rid,
                bucket=bucket,
                intent_check=fallback_intent_check("意图解析或校验失败"),
                reason="intent_parse_failure",
                raw_intent=raw_intent,
                raw_suggestion="",
                intent_errors=errs,
                suggestion_errors=[],
                latency_ms=(time.perf_counter() - t_all) * 1000.0,
            )
        intent_check = parsed_intent

    computed_st, computed_reason, _merged = compute_suggestion_type(record, intent_check)
    if suggestion_type is None and bucket != "suggestion":
        suggestion_type = computed_st
        escalation_reason = computed_reason
    elif suggestion_type is None:
        suggestion_type = computed_st
        escalation_reason = computed_reason
    elif suggestion_type == "escalation_suggestion" and not escalation_reason:
        escalation_reason = computed_reason or str(gold.get("escalation_reason") or "high_risk")
    elif suggestion_type != "escalation_suggestion":
        escalation_reason = ""

    parsed_output, raw_suggestion, reply_errs, suggestion_latency_ms, ok = run_suggestion_stage(
        args, record, intent_check, suggestion_type, escalation_reason
    )
    if not ok or parsed_output is None:
        return fallback_response(
            rid=rid,
            bucket=bucket,
            intent_check=intent_check,
            reason="suggestion_generation_failed",
            raw_intent=raw_intent,
            raw_suggestion=raw_suggestion,
            intent_errors=intent_errors,
            suggestion_errors=reply_errs,
            latency_ms=(time.perf_counter() - t_all) * 1000.0,
        )

    return {
        "id": rid,
        "bucket": bucket,
        "intent_check": intent_check,
        "suggestion_type": suggestion_type,
        "escalation_reason": escalation_reason,
        "output": parsed_output,
        "raw_intent": raw_intent,
        "raw_suggestion": raw_suggestion,
        "intent_errors": intent_errors,
        "suggestion_errors": suggestion_errors,
        "fallback_used": False,
        "status": "ok",
        "errors": [],
        "intent_latency_ms": round(intent_latency_ms, 1),
        "suggestion_latency_ms": round(suggestion_latency_ms, 1),
        "latency_ms": round((time.perf_counter() - t_all) * 1000.0, 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Two-stage after-sales assist suggestion prediction via vLLM")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000/v1")
    parser.add_argument("--model", default="after-sales-assist")
    parser.add_argument("--api-key", default="")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--http-retries", type=int, default=2)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--intent-max-tokens", type=int, default=256)
    parser.add_argument("--suggestion-max-tokens", type=int, default=768)
    parser.add_argument("--progress-every", type=int, default=20)
    args = parser.parse_args()

    records = load_jsonl(Path(args.dataset))
    if args.limit and args.limit > 0:
        records = records[: args.limit]
    if not records:
        raise SystemExit("dataset is empty")

    results: List[Optional[Dict[str, Any]]] = [None] * len(records)
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {
            pool.submit(predict_one, args, rec): i for i, rec in enumerate(records)
        }
        done = 0
        for fut in as_completed(future_map):
            i = future_map[fut]
            try:
                results[i] = fut.result()
            except Exception as exc:
                rec = records[i]
                results[i] = {
                    "id": str(rec.get("id", "")),
                    "bucket": infer_bucket(rec),
                    "status": "error",
                    "fallback_used": True,
                    "errors": [f"unexpected_error:{type(exc).__name__}:{exc}"],
                }
            done += 1
            if args.progress_every and (done % args.progress_every == 0 or done == len(records)):
                print(f"[predict] {done}/{len(records)}", file=sys.stderr)

    rows = [r for r in results if r is not None]
    write_jsonl(Path(args.out), rows)
    ok = sum(1 for r in rows if r.get("status") == "ok")
    fb = sum(1 for r in rows if r.get("status") == "fallback")
    err = sum(1 for r in rows if r.get("status") == "error")
    print(f"OK predictions -> {args.out} (n={len(rows)}, ok={ok}, fallback={fb}, error={err})")
    return 0 if err == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())