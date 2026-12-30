#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 manifest.json 中每个文件的 SHA256/行数，并可选校验 HMAC 签名。

对应方案：v2.7（一线客服辅助建议版）
严格用法（训练/评测启动前）：
  python scripts/verify_manifest.py \
    --manifest data/aftersales-v1.0/manifest.json \
    --require-signature
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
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


def verify_signature(manifest: Path, sig_path: Path, key_env: str) -> tuple[bool, str]:
    if not sig_path.is_file():
        return False, f"signature missing: {sig_path}"
    expected_line = sig_path.read_text(encoding="utf-8").strip()
    if not expected_line.startswith("hmac-sha256:"):
        return False, "signature format invalid"
    key = os.environ.get(key_env, "")
    if not key:
        return False, f"env {key_env} is empty"
    actual = "hmac-sha256:" + hmac.new(key.encode("utf-8"), manifest.read_bytes(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(actual, expected_line):
        return False, "HMAC mismatch"
    return True, "signature OK"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--root", default="", help="Data root; default: manifest parent directory")
    parser.add_argument("--sig", default="", help="Default: <manifest>.sig")
    parser.add_argument("--key-env", default="MANIFEST_HMAC_KEY")
    parser.add_argument("--require-signature", action="store_true")
    args = parser.parse_args()

    manifest_path = Path(args.manifest)
    if not manifest_path.is_file():
        raise SystemExit(f"manifest not found: {manifest_path}")
    root = Path(args.root) if args.root else manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    errors = []
    total = 0
    for item in manifest.get("files", []):
        rel = item.get("path", "")
        path = root / rel
        if not path.is_file():
            errors.append(f"file missing: {path}")
            continue
        count = count_lines(path)
        total += count
        if count != item.get("count"):
            errors.append(f"count mismatch {rel}: actual={count}, manifest={item.get('count')}")
        digest = sha256_file(path)
        if digest != item.get("sha256"):
            errors.append(f"sha256 mismatch {rel}: actual={digest[:12]}..., manifest={str(item.get('sha256'))[:12]}...")
        else:
            print(f"OK {rel}: count={count}, sha256={digest[:12]}...")

    sig_path = Path(args.sig) if args.sig else manifest_path.with_suffix(manifest_path.suffix + ".sig")
    sig_ok, sig_msg = verify_signature(manifest_path, sig_path, args.key_env)
    if sig_ok:
        print("OK", sig_msg)
    elif args.require_signature:
        errors.append(sig_msg)
    else:
        print("WARN:", sig_msg, "(use --require-signature for strict mode)")

    print(f"total records in manifest: {total}")
    if errors:
        for e in errors:
            print("ERROR:", e)
        return 1
    print("OK manifest integrity verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())