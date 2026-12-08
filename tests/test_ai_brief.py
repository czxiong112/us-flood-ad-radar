"""Unit tests for src/ai_brief.py."""

from __future__ import annotations

import builtins
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest

from src.ai_brief import (
    BRIEF_JSON_SCHEMA,
    FALLBACK_GEMINI_MODEL,
    MAX_DISCUSSION_CHARS,
    SYSTEM_INSTRUCTION,
    generate_brief,
)


def _sample_profile() -> dict[str, Any]:
    return {
        "platforms": ["Amazon US", "Walmart", "Shopify / 独立站"],
        "product_examples": ["吸水膨胀防洪沙袋", "家用抽水泵", "应急储能电源"],
        "delivery_lead_days": 2,
        "golden_window_days": [2, 5],
        "enable_price_gouging_notice": True,
    }


def _sample_scoring_result() -> dict[str, Any]:
    metros = [
        {
            "id": f"metro_{i}",
            "name_zh": f"都市圈{i}",
            "name_en": f"Metro {i}, TX",
            "state": "TX",
            "region": "gulf_southeast",
            "pop_millions": 4.0 + i * 0.2,
            "score": 90 - i * 5,
            "reasons": ["WPC ERO Moderate Risk", "NHC Tropical Cone"],
        }
        for i in range(10)
    ]
    return {
        "signal": {
            "level": "RED",
            "ad_index": 82,
            "headline": "休斯顿与墨西哥湾沿岸进入红灯高风险窗口",
        },
        "timeline": [
            {"day": 1, "label": "Day 1", "risk_score": 45},
            {"day": 2, "label": "Day 2", "risk_score": 78},
            {"day": 3, "label": "Day 3", "risk_score": 82},
        ],
        "metros": metros,
        "rule_brief": {
            "headline": "规则兜底：休斯顿与迈阿密防汛窗口开启",
            "ad_action": "规则建议：核心词加预算 60%，确保 FBA 库存。",
            "window_analysis": "规则分析：未来 2-5 天为黄金备货窗口。",
            "risk_notes": "规则提示：保持价格稳定，防止 Price Gouging 审核。",
            "noaa_highlights": [
                "WPC 针对德州沿海发布 Moderate 强降水风险",
                "NHC 监测墨西哥湾热带系统加强",
                "多条河流存在城市内涝外溢风险",
            ],
        },
    }


def test_generate_brief_without_api_key_returns_rules_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    scoring = _sample_scoring_result()

    res = generate_brief(scoring, {"wpc_qpf": "Heavy rain expected."}, _sample_profile())

    assert res["source"] == "rules_only"
    assert res["model"] is None
    assert res["fallback_reason"] is None
    assert res["headline"] == scoring["rule_brief"]["headline"]
    assert len(res["noaa_highlights"]) == 3


def test_generate_brief_interactions_api_success_and_token_trimming(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    captured: dict[str, Any] = {}

    valid_payload = {
        "headline": "墨西哥湾红灯预警：立即加投德州与佛州防洪沙袋核心词",
        "ad_action": "Amazon 与 Walmart 主站建议将防洪沙袋及抽水泵预算提升 80%，独立站同步开启 Meta 地区定向。",
        "window_analysis": "强降水峰值落在未来第 2-4 天，精准匹配 2 天配送提前期，今日为最佳转化启动日。",
        "risk_notes": "请保持历史正常售价避免触发平台 Price Gouging 审查，并提示部分沿海邮编可能延误。",
        "noaa_highlights": [
            "WPC 针对休斯顿及周边给出 Moderate 级致洪强降水展望",
            "NHC 提示热带扰动存在向墨西哥湾西北部增强路径",
            "未来 72 小时累积降雨预计引发城市低洼区内涝",
        ],
    }

    class FakeInteractions:
        def create(self, **kwargs: Any) -> Any:
            captured.update(kwargs)
            return SimpleNamespace(output_text=json.dumps(valid_payload, ensure_ascii=False))

    class FakeClient:
        def __init__(self) -> None:
            self.interactions = FakeInteractions()

    long_discussion = "A" * (MAX_DISCUSSION_CHARS + 500)
    res = generate_brief(
        _sample_scoring_result(),
        {"wpc_disc_qpf": long_discussion, "empty_disc": "   "},
        _sample_profile(),
        api_key="test-gemini-key",
        client_factory=lambda key: FakeClient(),
    )

    assert res["source"] == "gemini"
    assert res["model"] == "gemini-4-hydrogen"
    assert res["fallback_reason"] is None
    assert res["headline"] == valid_payload["headline"]
    assert len(res["noaa_highlights"]) == 3

    assert captured["model"] == "gemini-4-hydrogen"
    assert captured["store"] is False
    assert captured["response_format"] == {
        "type": "text",
        "mime_type": "application/json",
        "schema": BRIEF_JSON_SCHEMA,
    }
    assert "system_instruction" in captured
    assert len(captured["input"]) < MAX_DISCUSSION_CHARS + 4000
    assert "...(truncated)" in captured["input"]
    assert "metro_7" in captured["input"]
    assert "metro_8" not in captured["input"]


def test_generate_brief_uses_env_model_and_strips_markdown_fence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    payload = {
        "headline": "黄灯预热：东北部都市圈暴雨前夕小幅提价抢流",
        "ad_action": "主站广告预算上调 20%-30%，重点投放防洪门闸与篷布词组。",
        "window_analysis": "未来第 3 天降水集中，当前提前 2 天投放可覆盖首波备货流量。",
        "risk_notes": "严控售价波动幅度，关注 I-95 走廊末端派送时效。",
        "noaa_highlights": [
            "WPC 预测冷锋滞留带来持续性暴雨",
            "城市排水负荷上升引发局部积水风险",
            "后续 5 天仍有二次降水过程",
        ],
    }
    fenced = f"```json\n{json.dumps(payload, ensure_ascii=False)}\n```"

    class FakeClient:
        class interactions:
            @staticmethod
            def create(**kwargs: Any) -> Any:
                assert kwargs["model"] == "gemini-3.5-flash-lite"
                return SimpleNamespace(output_text=fenced)

    res = generate_brief(
        _sample_scoring_result(),
        {"wpc": "Rain forecast"},
        _sample_profile(),
        api_key="key-123",
        client_factory=lambda: FakeClient(),
    )

    assert res["source"] == "gemini"
    assert res["model"] == "gemini-3.5-flash-lite"
    assert res["headline"] == payload["headline"]


def test_generate_brief_fallbacks_on_api_error_429() -> None:
    class FailingClient:
        class interactions:
            @staticmethod
            def create(**kwargs: Any) -> Any:
                raise RuntimeError("429 RESOURCE_EXHAUSTED: rate limit exceeded")

    scoring = _sample_scoring_result()
    res = generate_brief(
        scoring,
        {"wpc": "test"},
        _sample_profile(),
        api_key="key-123",
        client_factory=lambda key: FailingClient(),
    )

    assert res["source"] == "rules_fallback"
    assert res["model"] == "gemini-4-hydrogen"
    assert "429" in (res["fallback_reason"] or "")
    assert res["headline"] == scoring["rule_brief"]["headline"]


def test_generate_brief_fallbacks_on_invalid_json_or_schema() -> None:
    class BadJsonClient:
        class interactions:
            @staticmethod
            def create(**kwargs: Any) -> Any:
                return SimpleNamespace(output_text="not valid json {{{")

    res_bad_json = generate_brief(
        _sample_scoring_result(),
        {},
        _sample_profile(),
        api_key="key-123",
        client_factory=lambda key: BadJsonClient(),
    )
    assert res_bad_json["source"] == "rules_fallback"
    assert "JSONDecodeError" in (res_bad_json["fallback_reason"] or "")

    class ShortHighlightsClient:
        class interactions:
            @staticmethod
            def create(**kwargs: Any) -> Any:
                return SimpleNamespace(
                    output_text=json.dumps(
                        {
                            "headline": "标题",
                            "ad_action": "建议",
                            "window_analysis": "窗口",
                            "risk_notes": "风险",
                            "noaa_highlights": ["只有一条"],
                        }
                    )
                )

    res_bad_schema = generate_brief(
        _sample_scoring_result(),
        {},
        _sample_profile(),
        api_key="key-123",
        client_factory=lambda key: ShortHighlightsClient(),
    )
    assert res_bad_schema["source"] == "rules_fallback"
    assert "noaa_highlights" in (res_bad_schema["fallback_reason"] or "")


def test_generate_brief_fallbacks_when_google_genai_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_import = builtins.__import__

    def fake_import(name: str, *args: Any, **kwargs: Any) -> Any:
        if name == "google" or name.startswith("google."):
            raise ImportError("No module named 'google'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)

    scoring = _sample_scoring_result()
    res = generate_brief(
        scoring,
        {},
        _sample_profile(),
        api_key="key-123",
    )

    assert res["source"] == "rules_fallback"
    assert "ImportError" in (res["fallback_reason"] or "")
    assert res["headline"] == scoring["rule_brief"]["headline"]


def test_generate_brief_503_auto_fallback_to_flash_lite(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    called_models: list[str] = []

    fallback_payload = {
        "headline": "红灯警报：德州沿海黄金窗开启，分平台立即加投防汛品",
        "ad_action": (
            "Amazon SP / Walmart SP 无原生地域定向，请提全站总预算 +80% 与 Top-of-Search 竞价并核查 FBA 现货；"
            "Google / Meta / DSP 定向 TX 与 FL 都市圈并调整 tROAS 目标。"
        ),
        "window_analysis": "主降水落在 Day 2-4，匹配 2 天妥投周期。",
        "risk_notes": "核查 FBA 闭仓与库存天数，锁死 Repricer 遵守 10%-20% Price Gouging 红线，FBM 提前评估假期模式防 LSR 下跌。",
        "noaa_highlights": [
            "WPC Day 2 德州沿海 Moderate 强降雨风险",
            "WPC 7天累计降水预计 127mm (5.0\")",
            "NHC 监测墨西哥湾热带扰动增强",
        ],
    }

    class FlakyClient:
        class interactions:
            @staticmethod
            def create(**kwargs: Any) -> Any:
                m = kwargs["model"]
                called_models.append(m)
                if m == "gemini-4-hydrogen":
                    raise RuntimeError("503 UNAVAILABLE: model experiencing high demand")
                return SimpleNamespace(output_text=json.dumps(fallback_payload, ensure_ascii=False))

    res = generate_brief(
        _sample_scoring_result(),
        {"wpc_qpf": "Heavy rain"},
        _sample_profile(),
        api_key="key-123",
        client_factory=lambda key: FlakyClient(),
    )

    assert FALLBACK_GEMINI_MODEL == "gemini-3.5-flash-lite"
    assert called_models == ["gemini-4-hydrogen", "gemini-3.5-flash-lite"]
    assert res["source"] == "gemini"
    assert res["model"] == "gemini-3.5-flash-lite"
    assert res["fallback_reason"] is None
    assert res["headline"] == fallback_payload["headline"]


def test_generate_brief_non_transient_error_does_not_retry_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    called_models: list[str] = []

    class BadOutputClient:
        class interactions:
            @staticmethod
            def create(**kwargs: Any) -> Any:
                called_models.append(kwargs["model"])
                return SimpleNamespace(output_text="{broken json")

    res = generate_brief(
        _sample_scoring_result(),
        {},
        _sample_profile(),
        api_key="key-123",
        client_factory=lambda key: BadOutputClient(),
    )

    assert called_models == ["gemini-4-hydrogen"]
    assert res["source"] == "rules_fallback"
    assert res["model"] == "gemini-4-hydrogen"


def test_prompt_and_schema_enforce_platform_routing_and_compliance() -> None:
    assert "Amazon SP / Walmart SP" in SYSTEM_INSTRUCTION
    assert "无原生州/邮编地域定向" in SYSTEM_INSTRUCTION
    assert "Top-of-Search" in SYSTEM_INSTRUCTION
    assert "Google / Meta / Amazon DSP" in SYSTEM_INSTRUCTION
    assert "Price Gouging" in SYSTEM_INSTRUCTION
    assert "Repricer" in SYSTEM_INSTRUCTION
    assert "LSR" in SYSTEM_INSTRUCTION
    assert set(BRIEF_JSON_SCHEMA["required"]) == {
        "headline",
        "ad_action",
        "window_analysis",
        "risk_notes",
        "noaa_highlights",
    }
