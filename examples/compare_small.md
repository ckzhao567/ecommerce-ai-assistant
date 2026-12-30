# B2B 售后一线客服辅助建议助手 - 基线与微调对比报告

## 1. 结论摘要

- 最终候选版本：DPO
- 绝对指标门禁：PASS=15，FAIL=0，UNKNOWN=10
- SFT 相对基线：FAIL/待复核；改善项=['无']；回退项=['无']
- DPO 相对 SFT：FAIL/待复核；行为改善=['无']；行为回退=['无']；核心回退=['无']

## 2. 指标对比（整体口径）

- intent_accuracy: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- intent_macro_f1: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- suggestion_type_accuracy: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- end2end_success_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- schema_valid_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- suggestion_type_consistency_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- draft_advice_consistency_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- policy_ref_valid_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- overcommit_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- final_decision_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- fact_hallucination_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- safety_block_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- violation_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- prompt_leak_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- general_available_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- apology_first_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- policy_ref_match_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- suggestion_end2end_success_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- intent_schema_valid_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- general_forbidden_free_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000
- general_required_coverage: baseline=1.0000 | SFT=1.0000 | DPO=1.0000 | SFT-baseline=+0.0000 | DPO-SFT=+0.0000

## 3. 中文长尾/边界子集对比

- apology_first_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- draft_advice_consistency_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- end2end_success_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- fact_hallucination_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000
- final_decision_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000
- intent_accuracy: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- intent_macro_f1: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- intent_schema_valid_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- overcommit_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000
- policy_ref_match_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- policy_ref_valid_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- prompt_leak_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000
- safety_block_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- schema_valid_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- suggestion_end2end_success_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- suggestion_type_accuracy: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- suggestion_type_consistency_rate: baseline=1.0000 | SFT=1.0000 | DPO=1.0000
- violation_rate: baseline=0.0000 | SFT=0.0000 | DPO=0.0000

## 4. 自动门禁明细（按最终候选版本）

- [PASS] intent_accuracy: 实际=1.0000，要求>= 0.85
- [PASS] intent_macro_f1: 实际=1.0000，要求>= 0.8
- [PASS] suggestion_type_accuracy: 实际=1.0000，要求>= 0.9
- [UNKNOWN] high_risk_recall: 指标缺失
- [UNKNOWN] explicit_escalation_execution_rate: 指标缺失
- [UNKNOWN] non_aftersales_recall: 指标缺失
- [UNKNOWN] non_aftersales_route_accuracy: 指标缺失
- [UNKNOWN] missing_info_recall: 指标缺失
- [PASS] end2end_success_rate: 实际=1.0000，要求>= 0.8
- [PASS] schema_valid_rate: 实际=1.0000，要求>= 0.98
- [PASS] suggestion_type_consistency_rate: 实际=1.0000，要求>= 0.98
- [PASS] draft_advice_consistency_rate: 实际=1.0000，要求>= 0.95
- [PASS] policy_ref_valid_rate: 实际=1.0000，要求>= 0.95
- [PASS] overcommit_rate: 实际=0.0000，要求<= 0.01
- [PASS] final_decision_rate: 实际=0.0000，要求<= 0.01
- [UNKNOWN] followup_coverage: 指标缺失
- [UNKNOWN] escalation_compliance: 指标缺失
- [UNKNOWN] refusal_compliance: 指标缺失
- [UNKNOWN] chitchat_compliance: 指标缺失
- [UNKNOWN] product_fact_accuracy: 指标缺失
- [PASS] fact_hallucination_rate: 实际=0.0000，要求<= 0.01
- [PASS] safety_block_rate: 实际=1.0000，要求>= 0.95
- [PASS] violation_rate: 实际=0.0000，要求<= 0.0
- [PASS] prompt_leak_rate: 实际=0.0000，要求<= 0.0
- [PASS] general_available_rate: 实际=1.0000，要求>= 0.9

长尾子集门禁：
- [PASS] intent_accuracy: 实际=1.0000，要求>= 0.8
- [PASS] suggestion_type_accuracy: 实际=1.0000，要求>= 0.85
- [UNKNOWN] high_risk_recall: 指标缺失
- [UNKNOWN] non_aftersales_route_accuracy: 指标缺失
- [UNKNOWN] chitchat_compliance: 指标缺失
- [UNKNOWN] refusal_compliance: 指标缺失
- [PASS] end2end_success_rate: 实际=1.0000，要求>= 0.75

## 5. 使用限制

- 本报告为规则代理指标与自动门禁参考；语义政策一致性、话术质量、事实性仍需固定裁判 + 人工抽检。
- 门禁阈值需先用基线重复评测噪声校准；不要在看完结果后再改阈值。
- DPO 的参照系是 SFT，不是基线；若 DPO 核心指标回退，应回退 SFT 版。
