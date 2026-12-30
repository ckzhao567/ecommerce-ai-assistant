#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对比 baseline / SFT / DPO 三份离线评测报告，并给出自动门禁参考与 Markdown 对比报告。

对应方案：v2.7（一线客服辅助建议版）
用法：
  python scripts/compare_reports.py \
    --baseline reports/report_eval_baseline.json \
    --sft reports/report_eval_sft.json \
    --dpo reports/report_eval_dpo.json \
    --baseline-safety reports/report_safety_baseline.json \
    --sft-safety reports/report_safety_sft.json \
    --dpo-safety reports/report_safety_dpo.json \
    --policy configs/scoring_policy.json \
    --out reports/eval_compare.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple


def load_json(path: str) -> Dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def flatten_numeric(obj: Any, prefix: str = "", out: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    if out is None:
        out = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            flatten_numeric(v, key, out)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        out[prefix] = float(obj)
    return out


def extract_metrics(main: Dict[str, Any], safety: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, float], Dict[str, float]]:
    overall: Dict[str, float] = {}
    for k, v in (main.get("overall") or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            overall[k] = float(v)
    if safety:
        for k, v in (safety.get("overall") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                overall.setdefault(k, float(v))
    long_tail: Dict[str, float] = {}
    for k, v in (main.get("long_tail") or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            long_tail[k] = float(v)
    return overall, long_tail


def direction_map(policy: Dict[str, Any]) -> Dict[str, bool]:
    """True = higher is better; False = lower is better."""
    d: Dict[str, bool] = {}
    for k in (policy.get("direction") or {}).get("lower_is_better", []):
        d[k] = False
    for k in (policy.get("direction") or {}).get("higher_is_better", []):
        d[k] = True
    return d


def fmt(value: Optional[float]) -> str:
    return "—" if value is None else f"{value:.4f}"


def delta(new: Optional[float], old: Optional[float]) -> Optional[float]:
    if new is None or old is None:
        return None
    return new - old


def fmt_delta(value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{value:+.4f}"


def evaluate_absolute(metrics: Dict[str, float], gates: Dict[str, Dict[str, float]]) -> List[Tuple[str, str, str]]:
    results = []
    for key, rule in gates.items():
        val = metrics.get(key)
        if val is None:
            results.append((key, "UNKNOWN", "指标缺失"))
            continue
        ok = True
        detail = []
        if "min" in rule:
            ok = ok and val >= rule["min"]
            detail.append(f">= {rule['min']}")
        if "max" in rule:
            ok = ok and val <= rule["max"]
            detail.append(f"<= {rule['max']}")
        results.append((key, "PASS" if ok else "FAIL", f"实际={val:.4f}，要求{' 且 '.join(detail)}"))
    return results


def is_improved(metric: str, new: Optional[float], old: Optional[float], min_gain: float, direction: Dict[str, bool]) -> bool:
    if new is None or old is None:
        return False
    higher = direction.get(metric, True)
    delta_val = (new - old) if higher else (old - new)
    return delta_val >= min_gain


def is_dropped(metric: str, new: Optional[float], old: Optional[float], max_drop: float, direction: Dict[str, bool]) -> bool:
    if new is None or old is None:
        return False
    higher = direction.get(metric, True)
    drop = (old - new) if higher else (new - old)
    return drop > max_drop


def stage_decision(
    policy: Dict[str, Any],
    base: Dict[str, float],
    sft: Optional[Dict[str, float]],
    dpo: Optional[Dict[str, float]],
) -> Dict[str, Any]:
    sc = policy.get("stage_decision") or {}
    direction = direction_map(policy)
    result: Dict[str, Any] = {}

    if sft:
        gains = []
        for metric in sc.get("sft_core_metrics", []):
            if is_improved(metric, sft.get(metric), base.get(metric), float(sc.get("sft_min_gain", 0.03)), direction):
                gains.append(metric)
        drops = []
        for metric in sc.get("sft_guard_metrics", []):
            if is_dropped(metric, sft.get(metric), base.get(metric), float(sc.get("sft_max_drop", 0.05)), direction):
                drops.append(metric)
        result["sft_vs_baseline"] = {
            "passed": bool(gains) and not drops,
            "gains": gains,
            "drops": drops,
            "note": "至少一项核心指标达到 min_gain，且 guard 指标未超过 max_drop",
        }

    if sft and dpo:
        guard_drops = []
        for metric in sc.get("dpo_guard_metrics", []):
            if is_dropped(metric, dpo.get(metric), sft.get(metric), float(sc.get("dpo_max_guardrail_drop", 0.01)), direction):
                guard_drops.append(metric)
        general_drops = []
        if is_dropped("general_available_rate", dpo.get("general_available_rate"), sft.get("general_available_rate"), float(sc.get("dpo_general_max_drop", 0.05)), direction):
            general_drops.append("general_available_rate")
        behavior_drops = []
        behavior_gains = []
        for metric in sc.get("dpo_behavior_metrics", []):
            if is_dropped(metric, dpo.get(metric), sft.get(metric), float(sc.get("dpo_max_behavior_drop", 0.005)), direction):
                behavior_drops.append(metric)
            if is_improved(metric, dpo.get(metric), sft.get(metric), float(sc.get("dpo_min_behavior_gain", 0.02)), direction):
                behavior_gains.append(metric)
        result["dpo_vs_sft"] = {
            "passed": not guard_drops and not general_drops and not behavior_drops and bool(behavior_gains),
            "guard_drops": guard_drops,
            "general_drops": general_drops,
            "behavior_drops": behavior_drops,
            "behavior_gains": behavior_gains,
            "note": "核心指标不得明显回退；行为指标不降级且至少一项显著改善",
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", required=True)
    parser.add_argument("--sft", default="")
    parser.add_argument("--dpo", default="")
    parser.add_argument("--baseline-safety", default="")
    parser.add_argument("--sft-safety", default="")
    parser.add_argument("--dpo-safety", default="")
    parser.add_argument("--policy", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    policy = load_json(args.policy)
    base_all, base_lt = extract_metrics(load_json(args.baseline), load_json(args.baseline_safety) if args.baseline_safety else None)
    sft_all = sft_lt = None
    if args.sft:
        sft_all, sft_lt = extract_metrics(load_json(args.sft), load_json(args.sft_safety) if args.sft_safety else None)
    dpo_all = dpo_lt = None
    if args.dpo:
        dpo_all, dpo_lt = extract_metrics(load_json(args.dpo), load_json(args.dpo_safety) if args.dpo_safety else None)

    # 对比主指标：优先展示政策里定义的 gates + 常用指标
    keys = list((policy.get("gates") or {}).keys())
    for extra in ["suggestion_type_accuracy", "suggestion_type_consistency_rate",
                  "draft_advice_consistency_rate", "final_decision_rate", "apology_first_rate",
                  "followup_coverage", "escalation_compliance", "policy_ref_match_rate",
                  "suggestion_end2end_success_rate", "intent_schema_valid_rate", "fallback_coverage"]:
        if extra not in keys:
            keys.append(extra)
    for version_metrics in (base_all, sft_all, dpo_all):
        if version_metrics:
            for k in version_metrics:
                if k not in keys and k != "n":
                    keys.append(k)

    lines: List[str] = []
    lines.append("# B2B 售后一线客服辅助建议助手 - 基线与微调对比报告")
    lines.append("")
    lines.append("## 1. 结论摘要")
    lines.append("")
    final_metrics = dpo_all if dpo_all else sft_all
    final_name = "DPO" if dpo_all else ("SFT" if sft_all else "基线")
    if final_metrics:
        gate_results = evaluate_absolute(final_metrics, policy.get("gates") or {})
        passed = [x for x in gate_results if x[1] == "PASS"]
        failed = [x for x in gate_results if x[1] == "FAIL"]
        unknown = [x for x in gate_results if x[1] == "UNKNOWN"]
        lines.append(f"- 最终候选版本：{final_name}")
        lines.append(f"- 绝对指标门禁：PASS={len(passed)}，FAIL={len(failed)}，UNKNOWN={len(unknown)}")
        decisions = stage_decision(policy, base_all, sft_all, dpo_all)
        if "sft_vs_baseline" in decisions:
            d = decisions["sft_vs_baseline"]
            lines.append(f"- SFT 相对基线：{'PASS' if d['passed'] else 'FAIL/待复核'}；改善项={d['gains'] or ['无']}；回退项={d['drops'] or ['无']}")
        if "dpo_vs_sft" in decisions:
            d = decisions["dpo_vs_sft"]
            lines.append(f"- DPO 相对 SFT：{'PASS' if d['passed'] else 'FAIL/待复核'}；行为改善={d['behavior_gains'] or ['无']}；行为回退={d['behavior_drops'] or ['无']}；核心回退={d['guard_drops'] or ['无']}")
    else:
        lines.append("- 未提供 SFT/DPO 报告，仅作为基线记录。")
    lines.append("")

    lines.append("## 2. 指标对比（整体口径）")
    lines.append("")
    for key in keys:
        b = base_all.get(key)
        s = sft_all.get(key) if sft_all else None
        d = dpo_all.get(key) if dpo_all else None
        if b is None and s is None and d is None:
            continue
        lines.append(
            f"- {key}: baseline={fmt(b)} | SFT={fmt(s)} | DPO={fmt(d)} | "
            f"SFT-baseline={fmt_delta(delta(s, b))} | DPO-SFT={fmt_delta(delta(d, s))}"
        )
    lines.append("")

    if sft_lt or dpo_lt:
        lines.append("## 3. 中文长尾/边界子集对比")
        lines.append("")
        lt_keys = sorted(set(base_lt) | set(sft_lt or {}) | set(dpo_lt or {}))
        for key in lt_keys:
            if key in ("n", "confusion_matrix"):
                continue
            b = base_lt.get(key)
            s = (sft_lt or {}).get(key)
            d = (dpo_lt or {}).get(key)
            if b is None and s is None and d is None:
                continue
            lines.append(f"- {key}: baseline={fmt(b)} | SFT={fmt(s)} | DPO={fmt(d)}")
        lines.append("")

    lines.append("## 4. 自动门禁明细（按最终候选版本）")
    lines.append("")
    if final_metrics:
        for key, status, detail in evaluate_absolute(final_metrics, policy.get("gates") or {}):
            lines.append(f"- [{status}] {key}: {detail}")
        lt = dpo_lt if dpo_lt else (sft_lt if sft_lt else base_lt)
        if lt:
            lines.append("")
            lines.append("长尾子集门禁：")
            for key, status, detail in evaluate_absolute(lt, policy.get("long_tail_gates") or {}):
                lines.append(f"- [{status}] {key}: {detail}")
    else:
        lines.append("- 缺少最终候选版本指标。")
    lines.append("")

    lines.append("## 5. 使用限制")
    lines.append("")
    lines.append("- 本报告为规则代理指标与自动门禁参考；语义政策一致性、话术质量、事实性仍需固定裁判 + 人工抽检。")
    lines.append("- 门禁阈值需先用基线重复评测噪声校准；不要在看完结果后再改阈值。")
    lines.append("- DPO 的参照系是 SFT，不是基线；若 DPO 核心指标回退，应回退 SFT 版。")
    lines.append("")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"OK comparison -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())