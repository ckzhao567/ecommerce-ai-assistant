#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成数据版本清单 manifest.json，并校验 4000 条总量契约（v2.7 一线客服辅助建议版）。

数据文件契约（总计 4000 条，DPO 1 对计 1 条）：
sft_train 2400、sft_val 240、dpo_train 620、dpo_val 80、
eval_frozen 500、safety_eval 160。
其中 dpo_train + dpo_val = 700 对，保持原 DPO 总量口径不变。
用法：
  python scripts/build_manifest.py \
    --dataset-dir /root/autodl-tmp/LLM微调/data/aftersales-v1.0 \
    --version v1.0 \
    --out /root/autodl-tmp/LLM微调/data/aftersales-v1.0/manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict

EXPECTED_COUNTS: Dict[str, int] = {
    "sft_train.jsonl": 2400,
    "sft_val.jsonl": 240,
    "dpo_train.jsonl": 620,
    "dpo_val.jsonl": 80,
    "eval_frozen.jsonl": 500,
    "safety_eval.jsonl": 160,
}
TOTAL_EXPECTED = 4000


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Build signed-ready dataset manifest")
    parser.add_argument("--dataset-dir", required=True, help="Directory containing the 6 JSONL files")
    parser.add_argument("--version", default="v1.0")
    parser.add_argument("--name", default="after-sales-assist-dataset")
    parser.add_argument("--out", default="", help="Default: <dataset-dir>/manifest.json")
    parser.add_argument("--skip-count-check", action="store_true", help="Only for temporary debug")
    args = parser.parse_args()

    root = Path(args.dataset_dir)
    if not root.is_dir():
        raise SystemExit(f"dataset dir not found: {root}")
    out = Path(args.out) if args.out else root / "manifest.json"

    files = []
    total = 0
    errors = []
    for filename, expected in EXPECTED_COUNTS.items():
        path = root / filename
        if not path.is_file():
            errors.append(f"缺少文件: {path}")
            continue
        count = count_lines(path)
        total += count
        if not args.skip_count_check and count != expected:
            errors.append(f"{filename} 行数={count}，要求={expected}")
        files.append({
            "path": filename,
            "count": count,
            "sha256": sha256_file(path),
        })

    if not args.skip_count_check and total != TOTAL_EXPECTED:
        errors.append(f"总行数={total}，要求={TOTAL_EXPECTED}")
    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1

    manifest = {
        "dataset_name": args.name,
        "version": args.version,
        "files": files,
        "split_policy": "group_by_query_id",
        "label_distribution": {"intent": {}, "suggestion_type": {}},
        "schema_version": "v2.7",
        "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"OK manifest -> {out} (total={total})")
    for f in files:
        print(f"  {f['path']}: {f['count']} 条, sha256={f['sha256'][:12]}...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())