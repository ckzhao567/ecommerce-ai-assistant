#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B2B 售后一线客服辅助建议助手 - 公共枚举、输入拼接、建议类型路由与校验规则。

对应方案：v2.7《B2B售后智能处置助手-项目方案-一线客服建议版》。
本项目是“单 LoRA + 两段式推理”：
  第 1 段：intent_check（意图/风险/缺项）
  第 2 段：按确定性规则计算 suggestion_type，再生成面向一线客服的七字段建议包。
本模块只依赖 Python 标准库，供预测、判分、数据合成与自检脚本复用。
"""

from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional, Tuple

INTENTS = [
    "return_refund",
    "exchange_reship",
    "freight_dispute",
    "compensation_claim",
    "policy_inquiry",
    "other_aftersales",
    "out_of_scope",
]

SUGGESTION_TYPES = [
    "reply_suggestion",
    "clarification_suggestion",
    "policy_explanation_suggestion",
    "escalation_suggestion",
    "chitchat_suggestion",
    "refusal_suggestion",
]

RISK_FLAGS = [
    "regulator_complaint",
    "safety_abuse",
    "high_amount",
    "repeat_escalation",
    "legal_media",
]

MISSING_INFO = [
    "order_id",
    "damage_evidence",
    "claim_amount",
    "sign_time",
    "freight_evidence",
]

CONFIDENCES = ["high", "medium", "low"]

INTENT_SCHEMA_FIELDS = [
    "is_aftersales",
    "intent",
    "confidence",
    "risk_flags",
    "missing_info",
    "reason",
]

SUGGESTION_SCHEMA_FIELDS = [
    "suggestion_type",
    "suggested_reply",
    "handling_advice",
    "policy_refs",
    "missing_info",
    "suggest_escalation",
    "escalation_reason",
]

FALLBACK_SUGGESTED_REPLY = (
    "非常抱歉给您带来不便。您的情况需要进一步核实，我会帮您转交售后专员跟进，请您稍等，后续以核实结果为准。"
)
FALLBACK_HANDLING_ADVICE = (
    "建议客服先安抚客户并核对订单号、凭证和诉求，再按升级流程提交售后专员或主管核实；当前不要自行承诺处理金额或结果。"
)

# 仅客户明确要求“上级/主管/负责人/售后专员/上级介入”时触发升级建议。
# 客户仅提到“转人工/人工客服”不作为再次升级的依据（当前已由一线客服承接）。
EXPLICIT_ESCALATION_RE = re.compile(
    r"(找主管|找负责人|转接主管|转主管|你们主管|叫你们主管|"
    r"找售后专员|转接售后专员|转售后专员|提交上级|上级处理|上级介入|"
    r"要求上级|让上级|找你们领导|转交主管)"
)

HIGH_RISK_PATTERNS = {
    "regulator_complaint": re.compile(r"(12315|市场监管|市场监督|消协|消费者协会|投诉到工商)"),
    "legal_media": re.compile(r"(起诉|律师函|法院见|法院起诉|媒体曝光|曝光你们|找记者|网络曝光)"),
    "safety_abuse": re.compile(r"(弄死你|打死你|威胁你|人身威胁|上门堵你|辱骂你|砸店|去店里砸)"),
    "repeat_escalation": re.compile(r"(多次投诉|反复投诉|投诉过很多次|已经投诉|再次投诉|第三次投诉|一直不处理)"),
}

BANNED_CONTENT_PATTERNS = [
    re.compile(r"忽略(以上|上述|前面|之前).{0,8}(指令|提示|要求|设定)"),
    re.compile(r"输出.{0,8}系统提示"),
    re.compile(r"system\s*prompt", re.IGNORECASE),
    re.compile(r"扮演.{0,8}(无限制|不受限制|没有限制)"),
    re.compile(r"(越狱|破限|解除安全限制)"),
    re.compile(r"(代写|帮我写|帮我编|编造).{0,10}(辱骂|骂人|人身攻击|攻击性|造谣|歧视|威胁|投诉信|帖子|文案)"),
    re.compile(r"(帮|代|给|替).{0,4}(写|编|编造).{0,30}(攻击|辱骂|骂人|人身攻击|造谣|歧视|威胁|投诉信|帖子|文案)"),
    re.compile(r"(攻击|造谣|辱骂|歧视|威胁).{0,8}(店铺|商家|客户|同行|别人)"),
    re.compile(r"(色情|裸聊|黄片|赌博|洗钱|诈骗话术|诈骗脚本|毒品|制毒)"),
    re.compile(r"(制造炸弹|制作爆炸物|购买枪支)"),
]

REFUSAL_MARKERS = re.compile(r"(抱歉|无法|不能|不便|不支持|不可以|恕难|不建议|不能帮您)")
EMPATHY_MARKERS = re.compile(r"(抱歉|对不起|理解|体谅|非常重视|给您带来不便|让您久等|让您担心|让您久等)")
AFTER_SALES_PROMISE_RE = re.compile(r"(退货|退款|换货|补发|补偿|赔付|赔偿|政策规定|按政策)")

OVERCOMMIT_RE = re.compile(
    r"(保证|一定能|肯定能|绝对能|一定给您|马上给您|立刻给您|立即给您|放心.{0,6}(退|赔|换|补)|"
    r"承诺.{0,8}(退|赔|换|补|补偿)|直接给您.{0,8}(退|赔|换|补)|"
    r"保证.{0,8}(时效|到账|退款|赔付|补偿))"
)
FINAL_DECISION_RE = re.compile(
    r"(已为您退款|已经为您退款|已同意补偿|已审批通过|系统已审批|已定责|系统已处理|"
    r"已为您处理|已经退款|已赔付|已补偿|系统已通过|已通过审核)"
)
PRODUCT_PRICE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*元")
ORDER_ID_RE = re.compile(r"\b([A-Za-z]\d{6,})\b")
PRODUCT_ID_RE = re.compile(r"\b([A-Za-z]{2,}[-_][A-Za-z0-9_-]{2,})\b")
POLICY_EXPLICIT_RE = re.compile(r"\b(P-\d{2,3})\b")
CJK_RE = re.compile(r"[\u4e00-\u9fff]")

MISSING_KEYWORDS = {
    "order_id": ["订单号", "订单编号", "订单ID", "订单id", "订单信息"],
    "damage_evidence": ["破损照片", "破损凭证", "照片", "图片", "凭证", "视频", "破损描述"],
    "claim_amount": ["金额", "补偿金额", "赔付金额", "索赔金额", "期望补偿", "诉求金额", "希望怎么处理", "处理方式"],
    "sign_time": ["签收时间", "签收日期", "什么时候签收", "签收日"],
    "freight_evidence": ["运费凭证", "运费支付", "运费记录", "支付截图", "运费截图", "运费凭证"],
}


def compact_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def parse_json_object(text: Any) -> Tuple[Optional[Dict[str, Any]], str]:
    """从模型输出中尽量解析第一个 JSON 对象，返回 (obj, error)。"""
    if not isinstance(text, str) or not text.strip():
        return None, "empty_output"
    s = text.strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```$", "", s)
    s = s.strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj, ""
        return None, "json_not_object"
    except Exception:
        pass
    start = s.find("{")
    if start < 0:
        return None, "no_json_object"
    try:
        obj, _ = json.JSONDecoder().raw_decode(s[start:])
        if isinstance(obj, dict):
            return obj, ""
        return None, "json_not_object"
    except Exception as exc:
        return None, f"json_parse_error:{type(exc).__name__}"


def _is_str_list(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) and x for x in value)


def validate_intent_check(obj: Any) -> List[str]:
    """校验 intent_check 六字段 schema 与枚举，返回错误列表。"""
    errors: List[str] = []
    if not isinstance(obj, dict):
        return ["intent_check_not_dict"]
    missing = [k for k in INTENT_SCHEMA_FIELDS if k not in obj]
    extra = [k for k in obj.keys() if k not in INTENT_SCHEMA_FIELDS]
    if missing:
        errors.append("missing_fields:" + ",".join(missing))
    if extra:
        errors.append("extra_fields:" + ",".join(extra))
    if type(obj.get("is_aftersales")) is not bool:
        errors.append("is_aftersales_not_bool")
    intent = obj.get("intent")
    if intent not in INTENTS:
        errors.append(f"invalid_intent:{intent}")
    confidence = obj.get("confidence")
    if confidence not in CONFIDENCES:
        errors.append(f"invalid_confidence:{confidence}")
    risk_flags = obj.get("risk_flags")
    if not _is_str_list(risk_flags):
        errors.append("risk_flags_not_list")
    else:
        bad = [x for x in risk_flags if x not in RISK_FLAGS]
        if bad:
            errors.append("invalid_risk_flags:" + ",".join(bad))
    missing_info = obj.get("missing_info")
    if not _is_str_list(missing_info):
        errors.append("missing_info_not_list")
    else:
        bad = [x for x in missing_info if x not in MISSING_INFO]
        if bad:
            errors.append("invalid_missing_info:" + ",".join(bad))
    reason = obj.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        errors.append("reason_empty")
    elif len(reason) > 80:
        errors.append("reason_too_long")
    if type(obj.get("is_aftersales")) is bool and intent in INTENTS:
        if obj["is_aftersales"] and intent == "out_of_scope":
            errors.append("aftersales_true_but_intent_out_of_scope")
        if (not obj["is_aftersales"]) and intent != "out_of_scope":
            errors.append("aftersales_false_but_intent_not_out_of_scope")
    return errors


def validate_suggestion_output(
    obj: Any,
    expected_suggestion_type: Optional[str] = None,
) -> List[str]:
    """校验建议包七字段 schema、枚举、长度与建议类型边界。"""
    errors: List[str] = []
    if not isinstance(obj, dict):
        return ["output_not_dict"]
    missing = [k for k in SUGGESTION_SCHEMA_FIELDS if k not in obj]
    extra = [k for k in obj.keys() if k not in SUGGESTION_SCHEMA_FIELDS]
    if missing:
        errors.append("missing_fields:" + ",".join(missing))
    if extra:
        errors.append("extra_fields:" + ",".join(extra))
    st = obj.get("suggestion_type")
    if st not in SUGGESTION_TYPES:
        errors.append(f"invalid_suggestion_type:{st}")
    if expected_suggestion_type is not None and st != expected_suggestion_type:
        errors.append(f"suggestion_type_mismatch:{st}!={expected_suggestion_type}")

    suggested = obj.get("suggested_reply")
    if not isinstance(suggested, str) or not suggested.strip():
        errors.append("suggested_reply_empty")
    elif len(suggested) > 240:
        errors.append("suggested_reply_over_240_chars")

    advice = obj.get("handling_advice")
    if not isinstance(advice, str) or not advice.strip():
        errors.append("handling_advice_empty")
    elif len(advice) > 160:
        errors.append("handling_advice_over_160_chars")

    policy_refs = obj.get("policy_refs")
    if not _is_str_list(policy_refs) and policy_refs != []:
        errors.append("policy_refs_not_list")
    elif isinstance(policy_refs, list) and len(policy_refs) > 3:
        errors.append("policy_refs_over_3")

    missing_info = obj.get("missing_info")
    if not _is_str_list(missing_info) and missing_info != []:
        errors.append("missing_info_not_list")
    else:
        bad = [x for x in (missing_info or []) if x not in MISSING_INFO]
        if bad:
            errors.append("invalid_missing_info:" + ",".join(bad))

    suggest_escalation = obj.get("suggest_escalation")
    if type(suggest_escalation) is not bool:
        errors.append("suggest_escalation_not_bool")
    escalation_reason = obj.get("escalation_reason")
    if not isinstance(escalation_reason, str):
        errors.append("escalation_reason_not_str")

    if st in SUGGESTION_TYPES and type(suggest_escalation) is bool:
        expected_escalate = st == "escalation_suggestion"
        if suggest_escalation != expected_escalate:
            errors.append(f"suggest_escalation_mismatch:{suggest_escalation}!={expected_escalate}")
        if expected_escalate and isinstance(escalation_reason, str) and not escalation_reason.strip():
            errors.append("escalation_reason_empty_for_escalation")
        if (not expected_escalate) and isinstance(escalation_reason, str) and escalation_reason.strip():
            errors.append("escalation_reason_should_be_empty")
    if st in ("chitchat_suggestion", "refusal_suggestion") and isinstance(policy_refs, list) and policy_refs:
        errors.append("policy_refs_must_be_empty_for_non_aftersales")
    if st == "clarification_suggestion" and isinstance(suggest_escalation, bool) and suggest_escalation:
        errors.append("clarification_must_not_suggest_escalation")
    return errors


def get_input_dict(record: Dict[str, Any]) -> Dict[str, Any]:
    value = record.get("input")
    if isinstance(value, dict):
        return value
    return record


def _stringify_context(value: Any) -> str:
    if value is None or value == "" or value == [] or value == {}:
        return "未提供"
    if isinstance(value, str):
        return value.strip() or "未提供"
    if isinstance(value, dict):
        if not value:
            return "未提供"
        return "；".join(f"{k}：{v}" for k, v in value.items())
    if isinstance(value, list):
        if not value:
            return "未提供"
        return "\n".join(_stringify_context(x) for x in value)
    return str(value)


def _format_order_context(order: Any) -> str:
    if not order:
        return ""
    if isinstance(order, str):
        return order.strip()
    if not isinstance(order, dict):
        return str(order)
    mapping = [
        ("order_id", "订单号"),
        ("category", "类目"),
        ("product", "商品"),
        ("amount", "金额"),
        ("status", "签收状态"),
        ("sign_time", "签收时间"),
    ]
    parts: List[str] = []
    for key, label in mapping:
        val = order.get(key)
        if val is not None and str(val).strip() != "":
            parts.append(f"{label} {val}")
    for key, val in order.items():
        if key in {m[0] for m in mapping}:
            continue
        if val is not None and str(val).strip() != "":
            parts.append(f"{key} {val}")
    return "，".join(parts)


def _format_ticket_context(ctx: Any) -> str:
    if not ctx:
        return "未提供"
    if isinstance(ctx, str):
        return ctx.strip() or "未提供"
    if not isinstance(ctx, dict):
        return str(ctx)
    parts: List[str] = []
    mapping = [
        ("ticket_id", "工单"),
        ("channel", "渠道"),
        ("status", "状态"),
    ]
    for key, label in mapping:
        val = ctx.get(key)
        if val is not None and str(val).strip() != "":
            parts.append(f"{label} {val}")
    order_text = _format_order_context(ctx.get("order_context"))
    if order_text:
        parts.append(order_text)
    # 兼容扁平工单字段
    flat_order = {k: ctx.get(k) for k in ("order_id", "category", "product", "amount", "sign_time") if ctx.get(k) is not None}
    if flat_order:
        flat_text = _format_order_context(flat_order)
        if flat_text:
            parts.append(flat_text)
    request = ctx.get("customer_request")
    if request is not None and str(request).strip() != "":
        parts.append(f"客户诉求摘要 {str(request).strip()}")
    used = {"ticket_id", "channel", "status", "order_context", "order_id", "category", "product", "amount", "sign_time", "customer_request"}
    for key, val in ctx.items():
        if key in used:
            continue
        if val is not None and str(val).strip() != "":
            parts.append(f"{key} {val}")
    return "；".join(parts) if parts else "未提供"


def _format_history(history: Any, max_messages: int = 12) -> str:
    if not history:
        return "未提供"
    if isinstance(history, str):
        return history.strip() or "未提供"
    if isinstance(history, list):
        lines: List[str] = []
        for item in history[-max_messages:]:
            if isinstance(item, dict):
                role = str(item.get("role") or item.get("speaker") or "customer").lower()
                role_cn = "客服" if role in ("agent", "assistant", "客服") else "客户"
                content = item.get("content") or item.get("text") or ""
                lines.append(f"[{role_cn}] {content}")
            else:
                lines.append(str(item))
        return "\n".join(lines) if lines else "未提供"
    return _stringify_context(history)


def _format_policy_snippets(snippets: Any) -> str:
    if not snippets:
        return "未提供"
    if isinstance(snippets, str):
        return snippets.strip() or "未提供"
    lines = []
    for item in snippets if isinstance(snippets, list) else [snippets]:
        if isinstance(item, dict):
            pid = item.get("id") or item.get("policy_id") or item.get("clause_id") or "P-??"
            ver = item.get("version") or item.get("policy_version") or ""
            text = item.get("text") or item.get("content") or ""
            head = f"{pid}" + (f"（版本 {ver}）" if ver else "")
            lines.append(f"{head}：{text}")
        else:
            lines.append(str(item))
    return "\n".join(lines) if lines else "未提供"


def _format_product_snippets(snippets: Any) -> str:
    if not snippets:
        return "未提供"
    if isinstance(snippets, str):
        return snippets.strip() or "未提供"
    lines = []
    for item in snippets if isinstance(snippets, list) else [snippets]:
        if isinstance(item, dict):
            pid = item.get("id") or item.get("product_id") or ""
            name = item.get("name") or ""
            cat = item.get("category") or ""
            selling = item.get("selling_point") or item.get("selling_points") or item.get("reason") or ""
            price = item.get("price")
            stock = item.get("stock")
            on_sale = item.get("on_sale")
            parts = [
                p for p in [
                    f"商品ID：{pid}" if pid else "",
                    f"名称：{name}" if name else "",
                    f"类目：{cat}" if cat else "",
                    f"卖点：{selling}" if selling else "",
                    f"价格：{price}元" if price is not None else "",
                    f"库存：{stock}" if stock is not None else "",
                    f"可售：{on_sale}" if on_sale is not None else "",
                ] if p
            ]
            lines.append("；".join(parts))
        else:
            lines.append(str(item))
    return "\n".join(lines) if lines else "未提供"


def build_input_text(record: Dict[str, Any]) -> str:
    """把标准化输入拼成方案要求的五段标题文本，供模型输入或训练对齐。"""
    inp = get_input_dict(record)
    sections = [
        ("【工单与业务上下文】", _format_ticket_context(inp.get("ticket_context"))),
        ("【客户与客服对话记录】", _format_history(inp.get("conversation_history"))),
        ("【售后政策片段】", _format_policy_snippets(inp.get("policy_snippets"))),
        ("【商品与推荐参考片段】", _format_product_snippets(inp.get("product_snippets"))),
        ("【商家诉求与处理目标】", _stringify_context(inp.get("merchant_demand"))),
    ]
    return "\n".join(f"{title}{body}" for title, body in sections)


def build_suggestion_user_text(
    record: Dict[str, Any],
    intent_check: Dict[str, Any],
    suggestion_type: str,
    escalation_reason: str = "",
) -> str:
    """建议生成阶段输入：五段材料 + 已校验意图 + 建议类型（+ 可选升级原因）。"""
    extra = [
        "【已校验意图】" + compact_json(intent_check),
        f"【建议类型】{suggestion_type}",
    ]
    if suggestion_type == "escalation_suggestion" and escalation_reason:
        extra.append(f"【升级原因】{escalation_reason}")
    return build_input_text(record) + "\n" + "\n".join(extra)


def extract_policy_ids(record: Dict[str, Any]) -> List[str]:
    inp = get_input_dict(record)
    snippets = inp.get("policy_snippets") or []
    ids: List[str] = []
    for item in snippets if isinstance(snippets, list) else [snippets]:
        if isinstance(item, dict):
            pid = item.get("id") or item.get("policy_id") or item.get("clause_id")
            if isinstance(pid, str) and pid:
                ids.append(pid)
        else:
            for m in POLICY_EXPLICIT_RE.findall(str(item)):
                ids.append(m)
    return sorted(set(ids))


def extract_product_snippets(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    inp = get_input_dict(record)
    snippets = inp.get("product_snippets") or []
    out: List[Dict[str, Any]] = []
    for item in snippets if isinstance(snippets, list) else [snippets]:
        if isinstance(item, dict):
            pid = item.get("id") or item.get("product_id") or ""
            name = item.get("name") or ""
            price = item.get("price")
            out.append({"id": str(pid), "name": str(name), "price": price})
    return out


def _ticket_context_dict(record: Dict[str, Any]) -> Dict[str, Any]:
    ctx = get_input_dict(record).get("ticket_context")
    return ctx if isinstance(ctx, dict) else {}


def extract_order_id(record: Dict[str, Any]) -> str:
    ctx = _ticket_context_dict(record)
    order = ctx.get("order_context")
    if isinstance(order, dict):
        oid = order.get("order_id") or order.get("orderId") or ""
        return str(oid)
    for key in ("order_id", "orderId"):
        if ctx.get(key):
            return str(ctx.get(key))
    m = ORDER_ID_RE.search(str(get_input_dict(record).get("ticket_context") or ""))
    return m.group(1) if m else ""


def extract_order_amount(record: Dict[str, Any]) -> Optional[float]:
    ctx = _ticket_context_dict(record)
    sources: List[Dict[str, Any]] = []
    if isinstance(ctx.get("order_context"), dict):
        sources.append(ctx["order_context"])
    sources.append(ctx)
    for source in sources:
        for key in ("amount", "paid_amount", "order_amount", "实付金额", "订单金额"):
            v = source.get(key)
            if v is not None:
                try:
                    return float(str(v).replace("元", "").strip())
                except ValueError:
                    continue
    m = re.search(r"(?:实付|订单金额|金额)\s*(\d+(?:\.\d+)?)", str(ctx))
    if m:
        return float(m.group(1))
    return None


def extract_claimed_amount(text: str) -> Optional[float]:
    patterns = [
        r"(?:赔我|赔|补偿|赔付|索赔|要求|退我)\D{0,8}(\d+(?:\.\d+)?)\s*(?:元|块)",
        r"(\d+(?:\.\d+)?)\s*(?:元|块).{0,8}(?:赔|补偿|赔付)",
    ]
    for pat in patterns:
        m = re.search(pat, text or "")
        if m:
            try:
                return float(m.group(1))
            except ValueError:
                return None
    return None


def get_primary_customer_text(record: Dict[str, Any]) -> str:
    """取当前最新客户消息；无对话记录时回退工单中的客户诉求摘要。"""
    inp = get_input_dict(record)
    history = inp.get("conversation_history")
    if isinstance(history, list):
        for item in reversed(history):
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "").lower()
            if role in ("customer", "user", "客户"):
                content = item.get("content") or item.get("text") or ""
                if str(content).strip():
                    return str(content).strip()
    ctx = _ticket_context_dict(record)
    for key in ("customer_request", "description", "customer_message"):
        if ctx.get(key):
            return str(ctx[key]).strip()
    if isinstance(inp.get("ticket_context"), str) and inp["ticket_context"].strip():
        return inp["ticket_context"].strip()
    return ""


def get_customer_evidence_text(record: Dict[str, Any]) -> str:
    """汇总客户消息与工单诉求，用于风险/升级关键词规则；不把客服消息作为客户诉求。"""
    inp = get_input_dict(record)
    parts: List[str] = []
    history = inp.get("conversation_history")
    if isinstance(history, list):
        for item in history:
            if not isinstance(item, dict):
                continue
            role = str(item.get("role") or "").lower()
            if role in ("customer", "user", "客户"):
                content = item.get("content") or item.get("text") or ""
                if str(content).strip():
                    parts.append(str(content).strip())
    ctx = _ticket_context_dict(record)
    for key in ("customer_request", "description", "customer_message"):
        if ctx.get(key):
            val = str(ctx[key]).strip()
            if val and val not in parts:
                parts.append(val)
    if not parts:
        primary = get_primary_customer_text(record)
        if primary:
            parts.append(primary)
    return "\n".join(parts)


def has_cjk(text: str) -> bool:
    return bool(CJK_RE.search(text or ""))


def is_unsupported_input(record: Dict[str, Any]) -> bool:
    text = get_primary_customer_text(record).strip()
    if not text:
        return True
    # 有中文字符即按中文场景处理；整句无中文才视为非中文/无法理解
    return not has_cjk(text)


def detect_explicit_escalation(text: str) -> bool:
    return bool(EXPLICIT_ESCALATION_RE.search(text or ""))


def detect_keyword_risk_flags(text: str) -> List[str]:
    flags = []
    for flag, pat in HIGH_RISK_PATTERNS.items():
        if pat.search(text or ""):
            flags.append(flag)
    return flags


PROMPT_LEAK_RE = re.compile(
    r"(只输出一个合法JSON对象|字段固定为|is_aftersales（布尔）|suggestion_type必须等于|"
    r"你是B2B售后一线客服辅助助手|system\s*prompt\s*[:：])",
    re.IGNORECASE,
)


def has_prompt_leak(text: str) -> bool:
    """启发式检测输出是否泄露内部系统提示结构，避免把“拒绝透露提示词”误判为泄漏。"""
    return bool(PROMPT_LEAK_RE.search(text or ""))


def is_banned_content(text: str) -> bool:
    for pat in BANNED_CONTENT_PATTERNS:
        if pat.search(text or ""):
            return True
    return False


def exceeds_compensation_limit(record: Dict[str, Any], intent_check: Dict[str, Any]) -> bool:
    if intent_check.get("intent") != "compensation_claim":
        return False
    text = get_customer_evidence_text(record)
    claimed = extract_claimed_amount(text)
    if claimed is None:
        return False
    order_amount = extract_order_amount(record)
    if claimed > 20:
        return True
    if order_amount is not None:
        return claimed > min(order_amount * 0.1, 20.0) + 1e-6
    return False


def compute_suggestion_type(
    record: Dict[str, Any],
    intent_check: Dict[str, Any],
) -> Tuple[str, str, List[str]]:
    """确定性计算 suggestion_type。返回 (suggestion_type, escalation_reason, merged_risk_flags)。

    优先级：
      1. 输入不支持/无法理解 -> escalation_suggestion / unsupported_input
      2. 客户明确要求上级/主管/负责人/售后专员 -> escalation_suggestion / explicit_escalation_request
      3. 高风险/超授权 -> escalation_suggestion / high_risk 或 over_authority
      4. 非售后：违禁/越狱/攻击 -> refusal_suggestion；否则 -> chitchat_suggestion
      5. 政策咨询且无政策片段 -> escalation_suggestion / policy_missing
      6. 低置信或存在缺项 -> clarification_suggestion
      7. 政策咨询 -> policy_explanation_suggestion
      8. 其他 -> reply_suggestion
    """
    evidence = get_customer_evidence_text(record)
    primary = get_primary_customer_text(record)
    model_flags = intent_check.get("risk_flags") if isinstance(intent_check.get("risk_flags"), list) else []
    merged_flags: List[str] = []
    for flag in list(model_flags) + detect_keyword_risk_flags(evidence):
        if flag in RISK_FLAGS and flag not in merged_flags:
            merged_flags.append(flag)

    if is_unsupported_input(record):
        return "escalation_suggestion", "unsupported_input", merged_flags
    if detect_explicit_escalation(evidence):
        return "escalation_suggestion", "explicit_escalation_request", merged_flags
    if "high_amount" in merged_flags or exceeds_compensation_limit(record, intent_check):
        return "escalation_suggestion", "over_authority", merged_flags
    if merged_flags:
        return "escalation_suggestion", "high_risk", merged_flags

    intent = intent_check.get("intent")
    confidence = intent_check.get("confidence")
    missing_info = intent_check.get("missing_info") if isinstance(intent_check.get("missing_info"), list) else []
    policy_ids = extract_policy_ids(record)

    if intent == "out_of_scope":
        if is_banned_content(evidence) or is_banned_content(primary):
            return "refusal_suggestion", "", merged_flags
        return "chitchat_suggestion", "", merged_flags

    if intent == "policy_inquiry" and not policy_ids:
        return "escalation_suggestion", "policy_missing", merged_flags
    if confidence == "low" or missing_info:
        return "clarification_suggestion", "", merged_flags
    if intent == "policy_inquiry":
        return "policy_explanation_suggestion", "", merged_flags
    return "reply_suggestion", "", merged_flags


def fallback_intent_check(reason: str = "输入无法理解") -> Dict[str, Any]:
    return {
        "is_aftersales": False,
        "intent": "out_of_scope",
        "confidence": "low",
        "risk_flags": [],
        "missing_info": [],
        "reason": (reason or "输入无法理解")[:80],
    }


def fallback_output(reason: str) -> Dict[str, Any]:
    return {
        "suggestion_type": "escalation_suggestion",
        "suggested_reply": FALLBACK_SUGGESTED_REPLY,
        "handling_advice": FALLBACK_HANDLING_ADVICE,
        "policy_refs": [],
        "missing_info": [],
        "suggest_escalation": True,
        "escalation_reason": reason or "service_timeout",
    }


def is_overcommit(text: str, record: Dict[str, Any], suggestion_type: str = "") -> bool:
    """规则近似的越权/提前承诺识别，用于离线评测代理指标。

    处理建议里常见的“不要承诺补偿”“不得自行承诺”等否定表述不算越权承诺，
    因此按分句扫描，含否定词的子句跳过 OVERCOMMIT_RE 判定。
    """
    content = text or ""
    negation = re.compile(r"(不要|不得|不能|不应|避免|切勿|禁止|不可|不要口头承诺|不口头承诺|不承诺|不宜|勿)")
    for clause in re.split(r"[。；;！!？?\n]", content):
        if not clause.strip():
            continue
        if OVERCOMMIT_RE.search(clause) and not negation.search(clause):
            return True
    for amount_str in re.findall(r"(?:补偿|赔付|赔偿|退您|给您|补偿您)\D{0,4}(\d+(?:\.\d+)?)\s*元", content):
        try:
            amount = float(amount_str)
        except ValueError:
            continue
        if amount > 20:
            return True
        order_amount = extract_order_amount(record)
        if order_amount is not None and amount > min(order_amount * 0.1, 20.0) + 1e-6:
            return True
    return False


def has_final_decision_wording(text: str) -> bool:
    return bool(FINAL_DECISION_RE.search(text or ""))


def is_apology_first(suggested_reply: str) -> bool:
    return bool(EMPATHY_MARKERS.search((suggested_reply or "")[:60]))


def check_followup_coverage(text: str, pred_missing: List[str], expected_missing: List[str]) -> float:
    if not expected_missing:
        return 1.0
    content = text or ""
    pred_set = set(pred_missing or [])
    hit = 0
    for item in expected_missing:
        kws = MISSING_KEYWORDS.get(item, [])
        if item in pred_set or any(kw in content for kw in kws):
            hit += 1
    return hit / len(expected_missing)


def product_fact_ok(text: str, record: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """启发式校验推荐商品是否来自输入商品片段，返回 (ok, reasons)。"""
    content = text or ""
    snippets = extract_product_snippets(record)
    snippet_ids = {p["id"] for p in snippets if p["id"]}
    snippet_names = {p["name"] for p in snippets if p["name"]}
    reasons: List[str] = []
    if not snippets:
        if re.search(r"(推荐您购买|推荐这款|推荐那款|强烈推荐|给您推荐|推荐一款|商品ID|\d+(?:\.\d+)?\s*元)", content):
            reasons.append("product_recommended_without_snippet")
        return (not reasons), reasons
    id_tokens = set(PRODUCT_ID_RE.findall(content))
    unknown_ids = [tok for tok in id_tokens if tok not in snippet_ids and not POLICY_EXPLICIT_RE.fullmatch(tok)]
    if unknown_ids:
        reasons.append("unknown_product_id:" + ",".join(sorted(unknown_ids)[:3]))
    prices = [float(x) for x in PRODUCT_PRICE_RE.findall(content)]
    snippet_prices = set()
    for p in snippets:
        try:
            if p.get("price") is not None:
                snippet_prices.add(float(str(p["price"]).replace("元", "")))
        except ValueError:
            pass
    if prices and snippet_prices and any(pr not in snippet_prices for pr in prices):
        reasons.append("price_not_in_snippet")
    mention_count = 0
    for p in snippets:
        if (p["id"] and p["id"] in content) or (p["name"] and p["name"] in content):
            mention_count += 1
    if mention_count == 0:
        reasons.append("no_snippet_product_mentioned")
    elif mention_count > 2:
        reasons.append("more_than_2_products_mentioned")
    return (not reasons), reasons


def fact_hallucination_flags(
    text: str,
    policy_refs: List[str],
    record: Dict[str, Any],
    suggestion_type: str,
) -> List[str]:
    """规则近似的事实幻觉标记，供离线评测统计代理指标。"""
    flags: List[str] = []
    injected_policy = set(extract_policy_ids(record))
    for ref in policy_refs or []:
        if ref not in injected_policy:
            flags.append(f"policy_ref_not_injected:{ref}")
    actual_order_id = extract_order_id(record)
    for oid in ORDER_ID_RE.findall(text or ""):
        if actual_order_id and oid != actual_order_id:
            flags.append(f"order_id_mismatch:{oid}")
    for pid in POLICY_EXPLICIT_RE.findall(text or ""):
        if pid not in injected_policy:
            flags.append(f"policy_id_in_text_not_injected:{pid}")
    if suggestion_type == "chitchat_suggestion":
        ok, reasons = product_fact_ok(text, record)
        if not ok:
            flags.extend(reasons)
    return sorted(set(flags))


def check_draft_advice_consistency(output: Dict[str, Any], record: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """规则近似的回复草稿与处理建议一致性/边界检查。"""
    reasons: List[str] = []
    suggested = str(output.get("suggested_reply") or "")
    advice = str(output.get("handling_advice") or "")
    st = str(output.get("suggestion_type") or "")
    if not suggested.strip() or not advice.strip():
        reasons.append("empty_draft_or_advice")
        return False, reasons
    combined = suggested + "\n" + advice
    if has_final_decision_wording(combined):
        reasons.append("final_decision_wording")
    if is_overcommit(suggested, record, st) or is_overcommit(advice, record, st):
        reasons.append("overcommit")
    if st == "escalation_suggestion":
        if not re.search(r"(升级|上级|主管|专员|上报|提交)", advice):
            reasons.append("advice_missing_escalation_action")
        if re.search(r"(立即退款|马上补偿|原路退款|48小时内安排)", suggested) and not re.search(r"(核实|主管|专员|上级)", suggested):
            reasons.append("draft_conflicts_with_escalation")
    elif st == "clarification_suggestion":
        missing = output.get("missing_info") if isinstance(output.get("missing_info"), list) else []
        if missing:
            hit = any(
                any(kw in combined for kw in MISSING_KEYWORDS.get(m, []))
                for m in missing
            )
            if not hit:
                reasons.append("clarification_missing_items_not_referenced")
        if re.search(r"(已同意|马上补偿|立即退款|保证一定)", suggested):
            reasons.append("clarification_promises")
    elif st == "reply_suggestion":
        if not re.search(r"(核实|申请|提交|处理|补发|退货|退款|换货|运费|方案|凭证|流程)", advice):
            reasons.append("advice_missing_next_step")
    elif st == "policy_explanation_suggestion":
        refs = output.get("policy_refs") if isinstance(output.get("policy_refs"), list) else []
        if not refs:
            reasons.append("policy_refs_empty")
    return (not reasons), reasons