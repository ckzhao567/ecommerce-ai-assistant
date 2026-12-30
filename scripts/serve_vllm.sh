#!/usr/bin/env bash
# 启动 vLLM 单服务单别名 after-sales-assist，供 predict_vllm.py / 一线客服工作台业务网关调用。
# 说明：不合并 LoRA；base 模型与 adapter 分开加载；切换版本时只改 adapter 路径。
# 服务只面向内网客服工作台返回建议，不提供对客发送或业务执行接口。
#
# 用法：
#   bash scripts/serve_vllm.sh baseline
#   bash scripts/serve_vllm.sh sft saves/after-sales-assist-sft
#   bash scripts/serve_vllm.sh dpo saves/after-sales-assist-dpo

set -euo pipefail

VERSION_KEY="${1:-baseline}"
MODEL_PATH="${VLLM_MODEL_PATH:-/opt/models/Qwen2.5-7B-Instruct}"
HOST="${VLLM_HOST:-0.0.0.0}"
PORT="${VLLM_PORT:-8000}"
SERVED_NAME="after-sales-assist"
MAX_MODEL_LEN="${VLLM_MAX_MODEL_LEN:-4096}"
GPU_MEMORY="${VLLM_GPU_MEMORY_UTILIZATION:-0.90}"

case "${VERSION_KEY}" in
  baseline|base)
    echo "[serve_vllm] baseline: ${MODEL_PATH} (no adapter), alias=${SERVED_NAME}"
    exec vllm serve "${MODEL_PATH}" \
      --served-model-name "${SERVED_NAME}" \
      --host "${HOST}" --port "${PORT}" \
      --max-model-len "${MAX_MODEL_LEN}" \
      --gpu-memory-utilization "${GPU_MEMORY}" \
      --dtype bfloat16 \
      --disable-log-requests
    ;;
  sft)
    ADAPTER="${2:-saves/after-sales-assist-sft}"
    echo "[serve_vllm] sft: ${MODEL_PATH} + ${ADAPTER}, alias=${SERVED_NAME}"
    exec vllm serve "${MODEL_PATH}" \
      --served-model-name "qwen-base" \
      --host "${HOST}" --port "${PORT}" \
      --max-model-len "${MAX_MODEL_LEN}" \
      --gpu-memory-utilization "${GPU_MEMORY}" \
      --dtype bfloat16 \
      --enable-lora \
      --lora-modules "${SERVED_NAME}=${ADAPTER}" \
      --max-loras 1 \
      --max-lora-rank 16 \
      --disable-log-requests
    ;;
  dpo)
    ADAPTER="${2:-saves/after-sales-assist-dpo}"
    echo "[serve_vllm] dpo: ${MODEL_PATH} + ${ADAPTER}, alias=${SERVED_NAME}"
    exec vllm serve "${MODEL_PATH}" \
      --served-model-name "qwen-base" \
      --host "${HOST}" --port "${PORT}" \
      --max-model-len "${MAX_MODEL_LEN}" \
      --gpu-memory-utilization "${GPU_MEMORY}" \
      --dtype bfloat16 \
      --enable-lora \
      --lora-modules "${SERVED_NAME}=${ADAPTER}" \
      --max-loras 1 \
      --max-lora-rank 16 \
      --disable-log-requests
    ;;
  *)
    echo "Usage: bash scripts/serve_vllm.sh [baseline|sft|dpo] [adapter_path]" >&2
    exit 2
    ;;
esac