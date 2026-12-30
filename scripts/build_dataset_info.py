#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成/更新 LLaMA-Factory 的 data/dataset_info.json（仅注册训练与验证数据）。

设计原则：
- 只注册 4 个数据集：aftersales_sft_train、aftersales_sft_val、
  aftersales_dpo_train、aftersales_dpo_val；
- eval_frozen.jsonl / safety_eval.jsonl 不进入训练注册表，避免误训练；
- DPO 数据统一映射 system 列，保证意图与建议两段的系统提示词和推理一致；
- 注册前按 manifest 校验复制到 LLaMA-Factory/data 的文件行数与 SHA256；
- 若 dataset_info.json 已存在，保留其中其他数据集条目，只更新本项目 4 个键。
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

EXPECTED_FILES = {
    "sft_train.jsonl": "aftersales_sft_train",
    "sft_val.jsonl": "aftersales_sft_val",
    "dpo_train.jsonl": "aftersales_dpo_train",
    "dpo_val.jsonl": "aftersales_dpo_val",
}
FORBIDDEN_NAMES = ("eval_frozen", "safety_eval")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def count_lines(path: Path) -> int:
    n = 0
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                n += 1
    return n


def sharegpt_entry(filename: str) -> dict:
    return {
        "file_name": filename,
        "formatting": "sharegpt",
        "columns": {"messages": "messages"},
        "tags": {
            "role_tag": "role",
            "content_tag": "content",
            "user_tag": "user",
            "assistant_tag": "assistant",
            "system_tag": "system",
        },
    }


def dpo_entry(filename: str) -> dict:
    return {
        "file_name": filename,
        "ranking": True,
        "columns": {
            "prompt": "query",
            "system": "system",
            "chosen": "chosen",
            "rejected": "rejected",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, help="Versioned manifest.json")
    parser.add_argument("--data-dir", required=True, help="LLaMA-Factory/data directory")
    parser.add_argument("--out", default="", help="Default: <data-dir>/dataset_info.json")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    data_dir = Path(args.data_dir)
    out = Path(args.out) if args.out else data_dir / "dataset_info.json"
    if not manifest_path.is_file():
        raise SystemExit(f"manifest not found: {manifest_path}")
    if not data_dir.is_dir():
        raise SystemExit(f"data dir not found: {data_dir}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_files = {item["path"]: item for item in manifest.get("files", [])}

    errors = []
    new_entries = {}
    for filename, dataset_name in EXPECTED_FILES.items():
        if filename not in manifest_files:
            errors.append(f"manifest 缺少 {filename}")
            continue
        path = data_dir / filename
        if not path.is_file():
            errors.append(f"训练目录缺少 {path}")
            continue
        actual_count = count_lines(path)
        expected_count = manifest_files[filename]["count"]
        actual_sha = sha256_file(path)
        expected_sha = manifest_files[filename]["sha256"]
        if actual_count != expected_count:
            errors.append(f"{filename} 行数={actual_count} != manifest {expected_count}")
        if actual_sha != expected_sha:
            errors.append(f"{filename} sha256 与 manifest 不一致")
        if filename in ("dpo_train.jsonl", "dpo_val.jsonl"):
            new_entries[dataset_name] = dpo_entry(filename)
        else:
            new_entries[dataset_name] = sharegpt_entry(filename)

    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1

    existing = {}
    if out.is_file():
        existing = json.loads(out.read_text(encoding="utf-8"))
    for bad in FORBIDDEN_NAMES:
        for key in list(existing.keys()):
            if bad in key:
                errors.append(f"dataset_info 中存在不应注册的评测/安全数据集: {key}")
    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1

    existing.update(new_entries)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK dataset_info -> {out}")
    for name, entry in new_entries.items():
        if "ranking" in entry:
            print(f"  {name}: {entry['file_name']} (ranking=true, columns={entry['columns']})")
        else:
            print(f"  {name}: {entry['file_name']} (sharegpt, messages)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())