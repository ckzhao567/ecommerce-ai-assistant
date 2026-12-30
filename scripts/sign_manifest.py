#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""对 manifest.json 计算 HMAC-SHA256 签名，生成 manifest.sig。"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import os
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--sig", default="", help="Default: <manifest>.sig")
    parser.add_argument("--key-env", default="MANIFEST_HMAC_KEY")
    args = parser.parse_args()

    key = os.environ.get(args.key_env, "")
    if not key:
        raise SystemExit(f"环境变量 {args.key_env} 为空；请先 export {args.key_env}='...'")
    manifest = Path(args.manifest)
    if not manifest.is_file():
        raise SystemExit(f"manifest not found: {manifest}")
    sig_path = Path(args.sig) if args.sig else manifest.with_suffix(manifest.suffix + ".sig")
    data = manifest.read_bytes()
    digest = hmac.new(key.encode("utf-8"), data, hashlib.sha256).hexdigest()
    sig_path.write_text(f"hmac-sha256:{digest}\n", encoding="utf-8")
    print(f"OK signature -> {sig_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())