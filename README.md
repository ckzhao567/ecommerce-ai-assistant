# B2B 售后一线客服辅助建议助手 - 实现代码包

本目录是《B2B售后智能处置助手-项目方案-一线客服建议版》v2.7 的配套实现代码，覆盖数据清单与注册、SFT/DPO 配置、vLLM 两段式预测、离线判分与三版对比。

项目定位：**只向一线客服提供建议包，不直接对接客户、不自动发送消息、不执行退款/赔付/派单，也不替客服或主管做最终处理决定。**

## 目录

- `configs/aftersales_sft.yaml`：单 LoRA SFT（rank=16, alpha=32, target=all, lr=5e-5, 2 epochs）。
- `configs/aftersales_dpo.yaml`：加载同线 SFT adapter 的混合任务 DPO（意图 200 对 + 建议 400 对 + 通用 100 对 = 700 对，其中 620 训练 / 80 验证；sigmoid, beta=0.1, lr=5e-6, 2 epochs；每 20 步保存并评估）。
- `configs/scoring_policy.json`：与 v2.7 方案对齐的门禁与指标方向。
- `scripts/after_sales_common.py`：枚举、五段输入拼接、确定性 `suggestion_type` 规则、schema 与语义校验。
- `scripts/after_sales_prompts.py`：意图校验提示与六类建议分支提示。
- `scripts/build_manifest.py`、`sign_manifest.py`、`verify_manifest.py`：数据版本清单、HMAC 签名、完整性校验。
- `scripts/build_dataset_info.py`、`check_dataset_registry.py`：只注册 4 个训练/验证数据集（SFT 训练/验证、DPO 训练/验证），不注册评测/安全集；DPO 数据带 `system` 列。
- `scripts/serve_vllm.sh`：vLLM 启动脚本，业务别名统一 `after-sales-assist`，不合并 LoRA。
- `scripts/predict_vllm.py`：两段式预测；建议桶可复用上游已校验意图与建议类型，其余桶走完整流水线。
- `scripts/score_eval.py`：离线规则判分，输出总体、分桶、分建议类型、长尾、混淆矩阵、失败样例。
- `scripts/compare_reports.py`：baseline / SFT / DPO 对比与门禁参考。
- `examples/`：4 条 v2.7 冒烟样例与对应预测，不代表正式数据分布。

验证版合成数据生成脚本位于上级目录：
`../售后数据合成/tools/build_v27_assist_data.py`。它只用于验证方案设计、跑通训练与评测流程，不作为正式公开数据来源结论。

## 最短自检（本地，无需 GPU）

```bash
cd B2B售后智能处置助手-实现代码
python scripts/score_eval.py --selfcheck
python scripts/score_eval.py \
  --dataset examples/eval_small.jsonl \
  --pred examples/pred_small.jsonl \
  --out examples/report_small.json
python scripts/compare_reports.py \
  --baseline examples/report_small.json \
  --sft examples/report_small.json \
  --dpo examples/report_small.json \
  --policy configs/scoring_policy.json \
  --out examples/compare_small.md
```

## 数据与训练最短命令（Linux GPU）

```bash
# 1) 生成验证版测试数据（纯合成，仅用于跑通流程）
python 售后数据合成/tools/build_v27_assist_data.py --out 售后数据合成/out_v27_assist --seed 42
export DATA=/path/to/after-sales-assist/data

# 2) 数据清单与完整性校验
python scripts/build_manifest.py --dataset-dir $DATA --version v1.0 --out $DATA/manifest.json
export MANIFEST_HMAC_KEY='replace-me'
python scripts/sign_manifest.py --manifest $DATA/manifest.json
python scripts/verify_manifest.py --manifest $DATA/manifest.json --root $DATA --require-signature

# 3) 注册 LLaMA-Factory 训练/验证数据集（不注册 eval_frozen / safety_eval）
cp $DATA/sft_train.jsonl $DATA/sft_val.jsonl $DATA/dpo_train.jsonl $DATA/dpo_val.jsonl $LFDATA/
python scripts/build_dataset_info.py --manifest $DATA/manifest.json --data-dir $LFDATA
python scripts/check_dataset_registry.py --data-dir $LFDATA --manifest $DATA/manifest.json

# 4) baseline 推理与判分
bash scripts/serve_vllm.sh baseline
python scripts/predict_vllm.py --base-url http://127.0.0.1:8000/v1 --model after-sales-assist \
  --dataset $DATA/eval_frozen.jsonl --out $REPORTS/pred_eval_baseline.jsonl --workers 4
python scripts/score_eval.py --dataset $DATA/eval_frozen.jsonl \
  --pred $REPORTS/pred_eval_baseline.jsonl --suite main --out $REPORTS/report_eval_baseline.json

# 5) SFT → 评 SFT → DPO → 评 DPO；安全评测同样用 safety_eval.jsonl + --suite safety
llamafactory-cli train $PROJECT/configs/aftersales_sft.yaml
bash scripts/serve_vllm.sh sft saves/after-sales-assist-sft
llamafactory-cli train $PROJECT/configs/aftersales_dpo.yaml
bash scripts/serve_vllm.sh dpo saves/after-sales-assist-dpo
```

## 注意

- 评审用 `eval_frozen.jsonl`（500 条，意图 170 + 建议 170 + 通用 160）与 `safety_eval.jsonl`（160 条）必须独立冻结、永不进训练；主指标与安全指标分开统计。
- DPO 数据总量仍为 700 对（1 对计 1 条），拆成 `dpo_train.jsonl` 620 对和 `dpo_val.jsonl` 80 对，两者均不进入冻结评测；`dpo_val` 只来自 val 模板池，用于训练中验证与 checkpoint 选择。
- `score_eval.py` 输出的是规则代理指标；固定裁判评分、人工抽检与安全复核仍需按方案补齐。
- 输出字段固定为 `suggestion_type / suggested_reply / handling_advice / policy_refs / missing_info / suggest_escalation / escalation_reason`；`suggestion_type` 仅六类：`reply_suggestion / clarification_suggestion / policy_explanation_suggestion / escalation_suggestion / chitchat_suggestion / refusal_suggestion`。
- 若 `compare_reports.py` 返回 FAIL/UNKNOWN，先看报告中的缺失项或失败样例，不要先改阈值。
- 如后续要把本服务接入客服工作台 Agent，保持 `POST /v1/after-sales/suggest` 契约与 `schema_version` 兼容；本服务只返回建议，不接客户发送通道，也不提供业务执行接口。