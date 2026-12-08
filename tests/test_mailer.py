"""Unit tests for src/mailer.py and src/state.py."""

from __future__ import annotations

import smtplib
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest

from src.mailer import (
    render_email_html,
    render_email_text,
    resolve_smtp_config,
    send_alert_email,
    should_send_email,
)
from src.state import append_history, load_history, load_state, save_state


def _sample_latest_doc(
    *,
    level: str = "RED",
    ad_index: int = 84,
    metros: list[dict[str, Any]] | None = None,
    timestamp_utc: str = "2026-09-15T00:30:00Z",
) -> dict[str, Any]:
    if metros is None:
        metros = [
            {
                "id": "houston_tx",
                "name_zh": "休斯顿都市圈",
                "name_en": "Houston, TX",
                "state": "TX",
                "region": "gulf_southeast",
                "pop_millions": 7.3,
                "score": 88,
                "reasons": ["WPC ERO Moderate Risk", "NHC Tropical Storm Watch"],
            },
            {
                "id": "miami_fl",
                "name_zh": "迈阿密都市圈",
                "name_en": "Miami, FL",
                "state": "FL",
                "region": "gulf_southeast",
                "pop_millions": 6.1,
                "score": 65,
                "reasons": ["NWS Flood Watch"],
            },
        ]
    affected = [m for m in metros if (m.get("score") or 0) > 0]
    return {
        "generated_at_utc": timestamp_utc,
        "generated_at_bjt": "2026-09-15 08:30 (UTC+8)",
        "generated_at_et": "2026-09-14 19:30 (UTC-5)",
        "project": {
            "title": "美国洪涝与飓风电商广告决策监控",
            "subtitle": "NOAA 一手气象数据驱动",
        },
        "signal": {
            "level": level,
            "ad_index": ad_index,
            "headline": "休斯顿与迈阿密都市圈强降雨预警升温",
        },
        "summary": {
            "total_metros": 45,
            "affected_metros_count": len(affected),
            "affected_pop_millions": round(sum(m["pop_millions"] for m in affected), 2),
        },
        "metros": metros,
        "ai_brief": {
            "source": "gemini",
            "model": "gemini-4-hydrogen",
            "headline": "墨西哥湾进入黄金防汛投放窗口",
            "ad_action": "Amazon 与 Walmart 立即拉升防洪沙袋和抽水泵核心词预算。",
            "window_analysis": "峰值落在未来 2-4 天，与 2 天 FBA 配送提前期高度匹配。",
            "risk_notes": "务必保持平台售价平稳，避免触发 Price Gouging 审核。",
            "noaa_highlights": [
                "WPC 德州沿海 Moderate 强降水风险",
                "NHC 墨西哥湾热带低压增强提示",
            ],
        },
    }


def test_resolve_smtp_config_presets_and_overrides() -> None:
    qq_cfg = resolve_smtp_config(
        {
            "SMTP_PROVIDER": "QQ",
            "SMTP_USER": "sender@qq.com",
            "SMTP_PASS": "authcode",
            "MAIL_TO": "a@qq.com, b@gmail.com ,",
        }
    )
    assert qq_cfg["host"] == "smtp.qq.com"
    assert qq_cfg["port"] == 465
    assert qq_cfg["use_ssl"] is True
    assert qq_cfg["mail_from"] == "sender@qq.com"
    assert qq_cfg["mail_to"] == ["a@qq.com", "b@gmail.com"]

    gmail_cfg = resolve_smtp_config({"SMTP_PROVIDER": "gmail"})
    assert gmail_cfg["host"] == "smtp.gmail.com"
    assert gmail_cfg["port"] == 587
    assert gmail_cfg["use_ssl"] is False

    override_cfg = resolve_smtp_config(
        {
            "SMTP_PROVIDER": "163",
            "SMTP_HOST": "smtp.custom.com",
            "SMTP_PORT": "587",
            "SMTP_USER": "u@custom.com",
            "MAIL_FROM": "alert@custom.com",
        }
    )
    assert override_cfg["host"] == "smtp.custom.com"
    assert override_cfg["port"] == 587
    assert override_cfg["use_ssl"] is False
    assert override_cfg["mail_from"] == "alert@custom.com"


def test_should_send_email_strategy_a_state_machine() -> None:
    now = datetime(2026, 9, 15, 12, 0, tzinfo=timezone.utc)

    # 1. Forced
    assert should_send_email(
        _sample_latest_doc(level="GREEN", ad_index=0, metros=[]),
        {"last_level": "GREEN"},
        force=True,
        now_utc=now,
    ) == (True, "forced")

    # 2. GREEN -> GREEN quiet
    assert should_send_email(
        _sample_latest_doc(level="GREEN", ad_index=5, metros=[]),
        {"last_level": "GREEN"},
        now_utc=now,
    ) == (False, "green_quiet")

    # 3. Escalations
    assert should_send_email(
        _sample_latest_doc(level="YELLOW", ad_index=40),
        {"last_level": "GREEN"},
        now_utc=now,
    ) == (True, "escalated")
    assert should_send_email(
        _sample_latest_doc(level="RED", ad_index=75),
        {"last_level": "YELLOW"},
        now_utc=now,
    ) == (True, "escalated")

    # 4. De-escalation
    assert should_send_email(
        _sample_latest_doc(level="GREEN", ad_index=8, metros=[]),
        {"last_level": "RED"},
        now_utc=now,
    ) == (True, "deescalated")

    # 5. Same level YELLOW/RED: new major metro (>= 3.0M) triggers
    recent = (now - timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert should_send_email(
        _sample_latest_doc(level="RED", ad_index=85),
        {
            "last_level": "RED",
            "last_email_at": recent,
            "last_top_metros": ["houston_tx"],
        },
        now_utc=now,
    ) == (True, "new_major_metro")

    # 6. Same level with only minor new metro (< 3.0M) within 24h -> debounced
    minor_metros = [
        {"id": "houston_tx", "pop_millions": 7.3, "score": 80},
        {"id": "savannah_ga", "pop_millions": 0.42, "score": 45},
    ]
    assert should_send_email(
        _sample_latest_doc(level="RED", ad_index=80, metros=minor_metros),
        {
            "last_level": "RED",
            "last_email_at": recent,
            "last_top_metros": ["houston_tx"],
        },
        now_utc=now,
    ) == (False, "debounced")

    # 7. Same level & same metros, >= 24h cooldown -> cooldown_refresh
    old_email = (now - timedelta(hours=24, minutes=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert should_send_email(
        _sample_latest_doc(level="YELLOW", ad_index=45),
        {
            "last_level": "YELLOW",
            "last_email_at": old_email,
            "last_top_metros": ["houston_tx", "miami_fl"],
        },
        now_utc=now,
    ) == (True, "cooldown_refresh")


def test_render_email_html_and_text_content() -> None:
    doc = _sample_latest_doc(level="RED", ad_index=84)
    html_out = render_email_html(doc, "escalated", dashboard_url="https://example.github.io/monitor/")
    text_out = render_email_text(doc, "escalated", dashboard_url="https://example.github.io/monitor/")

    assert "84/100" in html_out
    assert "休斯顿都市圈" in html_out
    assert "Price Gouging" in html_out
    assert "打开浏览器交互看板" in html_out
    assert "https://example.github.io/monitor/" in html_out
    assert "2026-09-15 08:30 (UTC+8)" in html_out

    assert "84/100" in text_out
    assert "休斯顿都市圈" in text_out
    assert "https://example.github.io/monitor/" in text_out

    deesc_html = render_email_html(_sample_latest_doc(level="GREEN", ad_index=5, metros=[]), "deescalated")
    assert "风险解除回调提醒" in deesc_html


def test_send_alert_email_missing_config_returns_safe_dict() -> None:
    res = send_alert_email(_sample_latest_doc(), "escalated", env={})
    assert res == {"sent": False, "error": "missing_smtp_config"}


def test_send_alert_email_ssl_and_starttls_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []

    class FakeSMTP:
        def __init__(self, host: str, port: int, timeout: int = 30) -> None:
            self.record: dict[str, Any] = {
                "host": host,
                "port": port,
                "ssl": False,
                "ehlo": 0,
                "starttls": False,
            }
            calls.append(self.record)

        def __enter__(self) -> FakeSMTP:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def ehlo(self) -> None:
            self.record["ehlo"] += 1

        def starttls(self) -> None:
            self.record["starttls"] = True

        def login(self, user: str, password: str) -> None:
            self.record["user"] = user
            self.record["password"] = password

        def sendmail(self, mail_from: str, mail_to: list[str], msg: str) -> None:
            self.record["mail_from"] = mail_from
            self.record["mail_to"] = mail_to
            self.record["msg"] = msg

    class FakeSMTPSSL(FakeSMTP):
        def __init__(self, host: str, port: int, timeout: int = 30) -> None:
            super().__init__(host, port, timeout=timeout)
            self.record["ssl"] = True

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTPSSL)

    ssl_res = send_alert_email(
        _sample_latest_doc(),
        "escalated",
        env={
            "SMTP_PROVIDER": "qq",
            "SMTP_USER": "bot@qq.com",
            "SMTP_PASS": "secret",
            "MAIL_TO": "a@qq.com,b@qq.com",
            "DASHBOARD_URL": "https://demo.github.io/app/",
        },
    )
    assert ssl_res["sent"] is True
    assert calls[0]["ssl"] is True
    assert calls[0]["port"] == 465
    assert calls[0]["mail_to"] == ["a@qq.com", "b@qq.com"]

    tls_res = send_alert_email(
        _sample_latest_doc(),
        "cooldown_refresh",
        env={
            "SMTP_PROVIDER": "gmail",
            "SMTP_USER": "bot@gmail.com",
            "SMTP_PASS": "apppass",
            "MAIL_TO": "team@gmail.com",
        },
    )
    assert tls_res["sent"] is True
    assert calls[1]["ssl"] is False
    assert calls[1]["starttls"] is True
    assert calls[1]["port"] == 587


def test_state_and_history_persistence(tmp_path: Path) -> None:
    state_file = tmp_path / "nested" / "state.json"
    assert load_state(state_file)["last_level"] == "GREEN"

    state_file.parent.mkdir(parents=True, exist_ok=True)
    state_file.write_text("{corrupt json", encoding="utf-8")
    assert load_state(state_file)["last_level"] == "GREEN"

    save_state(
        {
            "last_level": "RED",
            "last_email_at": "2026-09-15T00:30:00Z",
            "last_top_metros": ["houston_tx"],
            "last_ad_index": 84,
            "last_run_utc": "2026-09-15T00:30:00Z",
        },
        state_file,
    )
    loaded = load_state(state_file)
    assert loaded["last_level"] == "RED"
    assert loaded["last_top_metros"] == ["houston_tx"]

    history_file = tmp_path / "docs" / "data" / "history.json"
    assert load_history(history_file)["entries"] == []

    for idx in range(5):
        doc = _sample_latest_doc(
            ad_index=50 + idx,
            timestamp_utc=f"2026-09-1{idx + 1}T00:30:00Z",
        )
        append_history(doc, path=history_file, max_entries=3)

    # Re-append duplicate timestamp should deduplicate rather than grow
    append_history(
        _sample_latest_doc(ad_index=99, timestamp_utc="2026-09-15T00:30:00Z"),
        path=history_file,
        max_entries=3,
    )
    hist = load_history(history_file)
    assert len(hist["entries"]) == 3
    assert hist["entries"][-1]["ad_index"] == 99


def test_build_subject_45_char_mobile_formula_no_double_brackets() -> None:
    from src.mailer import _build_subject

    doc = _sample_latest_doc(level="RED", ad_index=63)
    doc["summary"]["affected_metros_count"] = 16
    doc["metros"][0]["name_zh"] = "奥兰多都市圈"
    diff = {"has_prev": True, "ad_index_delta": 18, "newly_entered": [{"id": "miami_fl", "name_zh": "迈阿密都市圈", "score": 65}]}

    s_esc = _build_subject(doc, "escalated", diff=diff)
    assert s_esc.startswith("🔴红灯升级 奥兰多等16城·指数63(↑+18)")
    assert len(s_esc) <= 45

    s_esc_nodelta = _build_subject(doc, "escalated", diff={"has_prev": False, "ad_index_delta": None})
    assert "(↑+" not in s_esc_nodelta
    assert "🔴红灯升级 奥兰多等16城·指数63 黄金窗加投" == s_esc_nodelta

    doc_yellow = _sample_latest_doc(level="YELLOW", ad_index=42)
    s_yellow = _build_subject(doc_yellow, "escalated", diff={"has_prev": True, "ad_index_delta": 12})
    assert s_yellow.startswith("🟡黄灯升级")
    assert "(↑+12)" in s_yellow

    s_new = _build_subject(doc, "new_major_metro", diff=diff)
    assert s_new.startswith("🟠新增大城 迈阿密入警·指数63(↑+18)")

    s_cool = _build_subject(doc, "cooldown_refresh", diff={"has_prev": True, "ad_index_delta": 0})
    assert s_cool.startswith("🔴持续红灯 16城受影响·指数63")

    s_cool_y = _build_subject(doc_yellow, "cooldown_refresh")
    assert s_cool_y.startswith("🟡持续预警")

    doc_green = _sample_latest_doc(level="GREEN", ad_index=5, metros=[])
    s_deesc = _build_subject(doc_green, "deescalated", diff={"has_prev": True, "ad_index_delta": -58})
    assert s_deesc == "🟢风险解除 全美退回绿灯·指数5(↓-58) 回调防汛预算"

    s_forced = _build_subject(doc, "forced", diff=diff)
    assert s_forced.startswith("[测试]")

    for subj in (s_esc, s_esc_nodelta, s_yellow, s_new, s_cool, s_cool_y, s_deesc, s_forced):
        assert len(subj) <= 45
        for forbidden in ("【【", "】】", "[[", "]]"):
            assert forbidden not in subj


def test_render_email_v2_cross_client_standards_and_4_quadrant_diff() -> None:
    doc = _sample_latest_doc(level="RED", ad_index=84)
    doc["metros"][0]["signals"] = [
        {"source": "cpc_3_7", "label": "CPC Flood", "plain_zh": "未来3-7天高概率强降雨与河洪"},
    ]
    doc["source_health"] = [{"id": f"src_{i}", "ok": True} for i in range(17)]

    prev_state = {
        "last_level": "YELLOW",
        "last_ad_index": 56,
        "last_run_utc": "2026-09-14T18:00:00Z",
        "last_metro_scores": {
            "houston_tx": 57,
            "tampa_fl": 48,
        },
    }

    html_out = render_email_html(
        doc,
        "escalated",
        dashboard_url="https://example.github.io/monitor/",
        prev_state=prev_state,
    )
    text_out = render_email_text(
        doc,
        "escalated",
        dashboard_url="https://example.github.io/monitor/",
        prev_state=prev_state,
    )

    # Cross-client HTML standards
    assert '<meta name="color-scheme" content="light dark"' in html_out
    assert '<meta name="supported-color-schemes" content="light dark"' in html_out
    assert "mso-hide:all" in html_out
    assert "&#847;&zwnj;&nbsp;" in html_out
    assert "<!--[if mso]>" in html_out
    assert "v:roundrect" in html_out
    assert "min-height:46px" in html_out
    assert 'bgcolor="#F8FAFC"' in html_out
    assert len(html_out.encode("utf-8")) < 80 * 1024

    # Strictly zero forbidden CSS layout properties
    lowered = html_out.lower()
    assert "display:flex" not in lowered
    assert "display: flex" not in lowered
    assert "display:grid" not in lowered
    assert "display: grid" not in lowered
    assert "position:absolute" not in lowered
    assert "position: absolute" not in lowered
    assert "float:" not in lowered

    # 4-Quadrant Diff + Plain-language signals + Platform Split + Guardrails + Health
    assert "较上次通报变化" in html_out
    assert "🆕 新入雷达" in html_out
    assert "🔺 风险升级" in html_out
    assert "⬇️ 已降温可回调预算" in html_out
    assert "▲+28" in html_out
    assert "▲+31" in html_out
    assert "未来3-7天高概率强降雨与河洪" in html_out
    assert "Amazon SP / Walmart SP" in html_out
    assert "Google / Meta / Walmart Display / DSP" in html_out
    assert "Repricer" in html_out
    assert "FBM" in html_out and "LSR" in html_out
    assert "NOAA 官方源 17/17 正常" in html_out

    # Synced plain text checks
    assert "=== 较上次变化 (DIFF) ===" in text_out
    assert "新入雷达" in text_out
    assert "风险升级" in text_out
    assert "已降温可回调预算" in text_out
    assert "Amazon SP / Walmart SP" in text_out
    assert "Price Gouging" in text_out
    assert "NOAA 官方源 17/17 正常" in text_out

