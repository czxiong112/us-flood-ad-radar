"""Gemini AI brief generation with strict Interactions API v1 and rule fallback."""

from __future__ import annotations

import inspect
import json
import os
import re
from typing import Any, Callable

from src.config.settings import DEFAULT_GEMINI_MODEL

FALLBACK_GEMINI_MODEL = "gemini-3.5-flash-lite"
MAX_DISCUSSION_CHARS = 1800

_TRANSIENT_ERROR_TOKENS = (
    "503",
    "429",
    "unavailable",
    "high demand",
    "resource_exhausted",
    "overloaded",
    "rate limit",
    "too many requests",
)

BRIEF_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "headline": {
            "type": "string",
            "description": "15到35字的简体中文核心商业决策结论标题",
        },
        "ad_action": {
            "type": "string",
            "description": (
                "简体中文分平台广告操作建议：必须明确区分 "
                "(1) Amazon SP / Walmart SP（无原生州/邮编地域定向：调整全站总预算、Top-of-Search 竞价、防汛词包并核查 FBA/WFS 区域仓库存）与 "
                "(2) Google Ads / Meta Ads / Walmart Display / Amazon DSP（按受灾州/都市圈精准地域定向；Google Smart Bidding 直接调预算与 tCPA/tROAS 目标值而非无效 Bid Modifier）"
            ),
        },
        "window_analysis": {
            "type": "string",
            "description": "结合配送提前期与未来1-7天窗口期的投放节奏分析，明确黄金加投窗与临灾防空烧边界（简体中文）",
        },
        "risk_notes": {
            "type": "string",
            "description": (
                "简体中文履约与合规风险提示：必须涵盖 FBA 闭仓与库存可售天数核查、"
                "州紧急状态 Price Gouging 10%–20% 限涨红线及自动调价器 (Repricer) 锁死历史稳定售价、"
                "以及自发货 (FBM) 卖家开启假期模式或延长备货时间防迟发率 (LSR) 暴跌"
            ),
        },
        "noaa_highlights": {
            "type": "array",
            "items": {"type": "string"},
            "minItems": 3,
            "maxItems": 5,
            "description": "3到5条提炼自NOAA官方气象讨论与风险信号的简体中文短句要点（降雨量优先使用 mm/英寸双单位）",
        },
    },
    "required": [
        "headline",
        "ad_action",
        "window_analysis",
        "risk_notes",
        "noaa_highlights",
    ],
    "additionalProperties": False,
}

SYSTEM_INSTRUCTION = (
    "你是服务于美国跨境电商卖家的气象商业决策分析师，专注防汛沙袋、防洪门闸、"
    "抽水泵、应急电源与防水篷布等应急品类的广告投放与库存调度。"
    "你必须严格基于输入的 NOAA 气象信号、受影响都市圈与商家业务档案输出简体中文 JSON，"
    "禁止编造未提供的城市或数值，保持客观、可执行、合规稳价。"
    "在 ad_action 中务必严格区分平台原生能力：Amazon SP / Walmart SP 无原生州/邮编地域定向，"
    "应通过全站总预算、Top-of-Search 竞价、防汛词包与 FBA/WFS 区域仓库存核查执行；"
    "Google / Meta / Amazon DSP / Walmart Display 支持按受灾州与都市圈精准地域定向"
    "（Google Smart Bidding 直接调整预算与 tCPA/tROAS 目标值，勿建议无效 Bid Modifier）。"
    "在 risk_notes 中务必覆盖 FBA 闭仓与库存可售天数、州紧急状态 Price Gouging 10%–20% 限涨红线与 "
    "Repricer 锁价上限、以及 FBM 主仓位于预警核心区时开启假期模式/延长备货以防 LSR 迟发率暴跌。"
)


def _copy_rule_brief(scoring_result: dict[str, Any]) -> dict[str, Any]:
    """Return a normalized copy of scoring_result['rule_brief']."""
    raw = dict(scoring_result.get("rule_brief") or {})
    highlights = raw.get("noaa_highlights")
    if not isinstance(highlights, list):
        highlights = []
    copied: dict[str, Any] = {
        "headline": str(raw.get("headline") or "暂无显著洪涝与飓风告警信号"),
        "ad_action": str(raw.get("ad_action") or "维持日常基础预算与正常竞价。"),
        "window_analysis": str(raw.get("window_analysis") or "当前未来1-7天暂无集中黄金备货窗口。"),
        "risk_notes": str(
            raw.get("risk_notes")
            or "请持续关注 FBA 闭仓与库存天数、Price Gouging 10%–20% 限涨红线与 Repricer 锁价，以及 FBM 假期模式防 LSR 暴跌。"
        ),
        "noaa_highlights": [str(item) for item in highlights if str(item).strip()],
    }
    if isinstance(raw.get("platform_actions"), dict):
        copied["platform_actions"] = dict(raw["platform_actions"])
    return copied


def _truncate_discussions(discussions: dict[str, Any] | None) -> dict[str, str]:
    """Truncate each NOAA discussion block to MAX_DISCUSSION_CHARS to control tokens."""
    if not discussions:
        return {}
    trimmed: dict[str, str] = {}
    for key, value in discussions.items():
        if value is None:
            continue
        text = str(value).strip()
        if not text:
            continue
        if len(text) > MAX_DISCUSSION_CHARS:
            text = text[:MAX_DISCUSSION_CHARS] + "...(truncated)"
        trimmed[str(key)] = text
    return trimmed


def _extract_top_metros(scoring_result: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    """Extract up to `limit` highest-scoring affected metros from scoring_result."""
    candidates = scoring_result.get("top_metros") or scoring_result.get("metros") or []
    affected = [m for m in candidates if isinstance(m, dict) and (m.get("score") or 0) > 0]
    affected.sort(key=lambda m: (m.get("score") or 0, m.get("pop_millions") or 0), reverse=True)
    compact: list[dict[str, Any]] = []
    for metro in affected[:limit]:
        reasons = metro.get("reasons") or metro.get("triggers")
        if not reasons and isinstance(metro.get("signals"), list):
            reasons = [
                str(s.get("label") or f"{s.get('source', 'NOAA')} ({s.get('severity', '')})").strip()
                for s in metro["signals"]
                if isinstance(s, dict)
            ]
        compact.append(
            {
                "id": metro.get("id"),
                "name_zh": metro.get("name_zh"),
                "name_en": metro.get("name_en"),
                "state": metro.get("state"),
                "region": metro.get("region"),
                "pop_millions": metro.get("pop_millions"),
                "score": metro.get("score"),
                "reasons": reasons or [],
            }
        )
    return compact


def _build_user_prompt(
    scoring_result: dict[str, Any],
    discussions: dict[str, Any] | None,
    profile: dict[str, Any],
) -> str:
    """Build compact JSON-context user prompt for Gemini Interactions API."""
    business_profile: dict[str, Any] = {
        "platforms": profile.get("platforms", []),
        "product_examples": profile.get("product_examples", []),
        "delivery_lead_days": profile.get("delivery_lead_days", 2),
        "golden_window_days": profile.get("golden_window_days", [2, 5]),
        "enable_price_gouging_notice": profile.get("enable_price_gouging_notice", True),
    }
    if isinstance(profile.get("platform_routing"), dict):
        business_profile["platform_routing"] = profile["platform_routing"]
    if isinstance(profile.get("compliance_guardrails"), dict):
        business_profile["compliance_guardrails"] = profile["compliance_guardrails"]

    payload = {
        "business_profile": business_profile,
        "signal": scoring_result.get("signal", {}),
        "timeline": scoring_result.get("timeline", []),
        "top_affected_metros": _extract_top_metros(scoring_result, limit=8),
        "noaa_discussions": _truncate_discussions(discussions),
    }
    return (
        "请根据以下 NOAA 实时气象评估结果、未来7天时间线、Top 受影响美国都市圈、"
        "官方气象讨论摘要与跨境电商业务档案，生成简体中文广告决策简报 JSON：\n\n"
        + json.dumps(payload, ensure_ascii=False, indent=2)
    )


def _create_client(api_key: str, client_factory: Callable[..., Any] | None) -> Any:
    """Create a Gemini client via custom factory (for tests) or official google-genai SDK."""
    if client_factory is not None:
        sig = inspect.signature(client_factory)
        positional = [
            p
            for p in sig.parameters.values()
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
        if len(positional) == 0 and not has_varargs:
            return client_factory()
        return client_factory(api_key)

    from google import genai

    return genai.Client(api_key=api_key)


def _extract_output_text(interaction: Any) -> str:
    """Extract text payload from a google-genai Interactions API response."""
    output_text = getattr(interaction, "output_text", None)
    if isinstance(output_text, str) and output_text.strip():
        return output_text.strip()

    outputs = getattr(interaction, "outputs", None)
    if isinstance(outputs, (list, tuple)):
        for item in reversed(outputs):
            text = getattr(item, "text", None)
            if isinstance(text, str) and text.strip():
                return text.strip()
            if isinstance(item, dict) and isinstance(item.get("text"), str) and item["text"].strip():
                return item["text"].strip()

    raise ValueError("Empty output_text from Gemini Interactions response")


def _parse_and_validate_brief(raw_text: str) -> dict[str, Any]:
    """Parse JSON string from model output and validate required schema fields."""
    cleaned = raw_text.strip()
    fence_match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Gemini output JSON is not an object")

    required_text_keys = ("headline", "ad_action", "window_analysis", "risk_notes")
    result: dict[str, Any] = {}
    for key in required_text_keys:
        val = parsed.get(key)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"Missing or empty string field: {key}")
        result[key] = val.strip()

    highlights = parsed.get("noaa_highlights")
    if not isinstance(highlights, list):
        raise ValueError("Field 'noaa_highlights' must be a list")
    cleaned_highlights = [str(item).strip() for item in highlights if str(item).strip()]
    if not (3 <= len(cleaned_highlights) <= 5):
        raise ValueError("Field 'noaa_highlights' must contain 3 to 5 non-empty items")
    result["noaa_highlights"] = cleaned_highlights
    return result


def _is_transient_model_error(exc: Exception) -> bool:
    """Return True when exception indicates transient overload / rate limit (503/429)."""
    msg = f"{type(exc).__name__}: {exc}".lower()
    return any(token in msg for token in _TRANSIENT_ERROR_TOKENS)


def _call_interactions_model(client: Any, model_name: str, user_prompt: str) -> dict[str, Any]:
    """Invoke Gemini Interactions API v1 and parse+validate structured JSON brief."""
    interaction = client.interactions.create(
        model=model_name,
        input=user_prompt,
        system_instruction=SYSTEM_INSTRUCTION,
        store=False,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": BRIEF_JSON_SCHEMA,
        },
    )
    raw_text = _extract_output_text(interaction)
    return _parse_and_validate_brief(raw_text)


def generate_brief(
    scoring_result: dict[str, Any],
    discussions: dict[str, Any],
    profile: dict[str, Any],
    api_key: str | None = None,
    model: str | None = None,
    client_factory: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Generate commercial decision brief via Gemini Interactions API with 1-hop model & rule fallback."""
    rule_brief = _copy_rule_brief(scoring_result)
    resolved_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()

    if not resolved_key:
        return {
            **rule_brief,
            "source": "rules_only",
            "model": model,
            "fallback_reason": None,
        }

    resolved_model = (model or os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL).strip()
    user_prompt = _build_user_prompt(scoring_result, discussions, profile)

    try:
        client = _create_client(resolved_key, client_factory)
    except Exception as exc:
        reason = f"{type(exc).__name__}: {str(exc)[:200]}"
        return {
            **rule_brief,
            "source": "rules_fallback",
            "model": resolved_model,
            "fallback_reason": reason,
        }

    try:
        ai_data = _call_interactions_model(client, resolved_model, user_prompt)
        result: dict[str, Any] = {
            **ai_data,
            "source": "gemini",
            "model": resolved_model,
            "fallback_reason": None,
        }
        if isinstance(rule_brief.get("platform_actions"), dict):
            result["platform_actions"] = dict(rule_brief["platform_actions"])
        return result
    except Exception as primary_exc:
        if _is_transient_model_error(primary_exc) and resolved_model != FALLBACK_GEMINI_MODEL:
            try:
                ai_data = _call_interactions_model(client, FALLBACK_GEMINI_MODEL, user_prompt)
                result = {
                    **ai_data,
                    "source": "gemini",
                    "model": FALLBACK_GEMINI_MODEL,
                    "fallback_reason": None,
                }
                if isinstance(rule_brief.get("platform_actions"), dict):
                    result["platform_actions"] = dict(rule_brief["platform_actions"])
                return result
            except Exception as fallback_exc:
                reason = (
                    f"{resolved_model}: {type(primary_exc).__name__}: {str(primary_exc)[:120]} | "
                    f"{FALLBACK_GEMINI_MODEL}: {type(fallback_exc).__name__}: {str(fallback_exc)[:120]}"
                )
                return {
                    **rule_brief,
                    "source": "rules_fallback",
                    "model": resolved_model,
                    "fallback_reason": reason,
                }

        reason = f"{type(primary_exc).__name__}: {str(primary_exc)[:200]}"
        return {
            **rule_brief,
            "source": "rules_fallback",
            "model": resolved_model,
            "fallback_reason": reason,
        }
