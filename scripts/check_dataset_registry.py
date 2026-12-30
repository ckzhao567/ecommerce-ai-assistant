#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""注册自检：检查 dataset_info.json、文件存在性、行数与 manifest 一致性。

在 LLaMA-Factory 根目录或任意目录均可执行：
  python scripts/check_dataset_registry.py \
    --data-dir /root/autodl-tmp/LLaMA-Factory/data \
    --dataset-info /root/autodl-tmp/LLaMA-Factory/data/dataset_info.json \
    --manifest /root/autodl-tmp/LLM微调/data/aftersales-v1.0/manifest.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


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
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--dataset-info", default="")
    parser.add_argument("--manifest", default="")
    parser.add_argument(
        "--required",
        nargs="+",
        default=["aftersales_sft_train", "aftersales_sft_val", "aftersales_dpo_train", "aftersales_dpo_val"],
    )
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    info_path = Path(args.dataset_info) if args.dataset_info else data_dir / "dataset_info.json"
    if not info_path.is_file():
        raise SystemExit(f"dataset_info not found: {info_path}")
    registry = json.loads(info_path.read_text(encoding="utf-8"))
    manifest_files = {}
    if args.manifest:
        manifest_path = Path(args.manifest)
        if not manifest_path.is_file():
            raise SystemExit(f"manifest not found: {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest_files = {item["path"]: item for item in manifest.get("files", [])}

    errors = []
    for key in registry:
        if "eval_frozen" in key or "safety" in key.lower():
            errors.append(f"注册表不应包含评测/安全集: {key}")

    for name in args.required:
        entry = registry.get(name)
        if not entry:
            errors.append(f"缺少注册项: {name}")
            continue
        file_name = entry.get("file_name", "")
        path = data_dir / file_name
        if not path.is_file():
            errors.append(f"{name} 数据文件不存在: {path}")
            continue
        count = count_lines(path)
        if name.endswith("_dpo_train") or name.endswith("_dpo_val"):
            if entry.get("ranking") is not True:
                errors.append(f"{name} 必须设置 ranking: true")
            cols = entry.get("columns", {})
            expected_cols = {"prompt": "query", "system": "system", "chosen": "chosen", "rejected": "rejected"}
            if cols != expected_cols:
                errors.append(f"{name} columns 应为 {expected_cols}，实际 {cols}")
        else:
            if entry.get("formatting") != "sharegpt":
                errors.append(f"{name} formatting 应为 sharegpt")
        if file_name in manifest_files:
            mf = manifest_files[file_name]
            if count != mf.get("count"):
                errors.append(f"{name} 行数={count} != manifest {mf.get('count')}")
            if sha256_file(path) != mf.get("sha256"):
                errors.append(f"{name} sha256 与 manifest 不一致")
        print(f"OK {name}: {count} 条 -> {path}")

    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1
    print("OK registry verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())