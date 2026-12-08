"""Comprehensive unit tests for src/notify/ zero-dependency multi-channel package."""

from __future__ import annotations

import json
import smtplib
import sys
import urllib.parse
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest
import requests

from src.notify import AlertPayload, NotificationDispatcher, truncate_utf8_bytes
from src.notify.channels import (
    BarkNotifier,
    BaseNotifier,
    DingTalkNotifier,
    DiscordNotifier,
    FeishuNotifier,
    GenericWebhookNotifier,
    NtfyNotifier,
    ResendEmailNotifier,
    SlackNotifier,
    SmtpEmailNotifier,
    TelegramNotifier,
    WeComNotifier,
)
from src.notify.channels.dingtalk import sign_dingtalk_webhook


def _make_sample_doc(metro_count: int = 6) -> dict[str, Any]:
    metros = []
    for idx in range(metro_count):
        metros.append(
            {
                "id": f"metro_{idx}",
                "name_zh": f"测试高危都市圈{idx}",
                "name_en": f"Test Metro {idx}",
                "state": "FL" if idx % 2 == 0 else "TX",
                "region": "gulf_southeast",
                "pop_millions": round(2.5 + idx * 0.7, 1),
                "score": max(15, 95 - idx * 12),
                "level": "RED" if idx < 2 else "YELLOW",
                "signals": [
                    {
                        "source": "cpc_3_7",
                        "label": f"CPC Flood #{idx}",
                        "plain_zh": f"未来3-7天强降雨叠加河道涨水风险信号，需关注防汛排涝与库存提前备货（批次{idx}）",
                    }
                ],
            }
        )
    return {
        "generated_at_utc": "2026-09-15T00:30:00Z",
        "generated_at_bjt": "2026-09-15 08:30 (UTC+8)",
        "generated_at_et": "2026-09-14 19:30 (UTC-5)",
        "signal": {"level": "RED", "ad_index": 76, "headline": "美东南多城进入红灯预警"},
        "summary": {
            "total_metros": 45,
            "affected_metros_count": len(metros),
            "affected_pop_millions": round(sum(m["pop_millions"] for m in metros), 1),
        },
        "metros": metros,
        "brief": {
            "source": "gemini",
            "headline": "奥兰多与休斯顿领衔红灯预警，黄金窗加速放量 <script>alert(1)</script>",
            "ad_action": "立即上调核心防洪沙袋、抽水泵、挡水板预算 50%-120%，并核查佛州与德州 FBA 库存深度。" * 4,
            "window_analysis": "未来 Day 2-5 处于 2 天履约黄金备货窗口。",
            "risk_notes": "严守 Price Gouging 稳价与 FBM 防 LSR 考核红线。",
            "noaa_highlights": ["WPC ERO Moderate Risk", "CPC 3-7天洪涝预警"],
        },
        "diff": {
            "has_prev": True,
            "prev_level": "YELLOW",
            "ad_index_delta": 22,
            "newly_entered": [{"id": "metro_0", "name_zh": "测试高危都市圈0", "state": "FL", "score": 95, "delta": 95}],
            "escalated": [{"id": "metro_1", "name_zh": "测试高危都市圈1", "state": "TX", "score": 83, "prev_score": 52, "delta": 31}],
            "cooled_down": [{"id": "seattle_wa", "name_zh": "西雅图都市圈", "state": "WA", "score": 0, "prev_score": 40, "delta": -40}],
        },
        "source_health": [{"id": f"s{i}", "ok": True} for i in range(17)],
    }


class FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        json_data: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        text: str = "ok",
    ) -> None:
        self.status_code = status_code
        self._json_data = json_data
        self.headers = headers or {}
        self.text = text

    def json(self) -> Any:
        if self._json_data is None:
            raise ValueError("no json")
        return self._json_data


def test_truncate_utf8_bytes_chinese_safe() -> None:
    text = "美国洪涝预警" * 500  # 9000 UTF-8 bytes
    out = truncate_utf8_bytes(text, 100)
    assert len(out.encode("utf-8")) <= 100
    assert out.endswith("...")
    # Ensure valid UTF-8 round-trip with no broken characters
    assert out.encode("utf-8").decode("utf-8") == out


def test_alert_payload_creation_and_compact_budget_preserves_url() -> None:
    doc = _make_sample_doc(metro_count=6)
    url = "https://example.github.io/us-flood-radar/"
    payload = AlertPayload.from_latest_doc(doc, "escalated", dashboard_url=url)

    assert payload.level == "RED"
    assert payload.ad_index == 76
    assert payload.ad_index_delta == 22
    assert len(payload.top_metros) == 5  # Capped at top 5
    assert payload.dashboard_url == url
    assert payload.html_body and payload.text_body

    as_dict = payload.to_dict()
    assert as_dict["level"] == "RED"
    assert as_dict["ad_index"] == 76
    assert as_dict["dashboard_url"] == url
    assert "html_body" not in as_dict

    # Tight UTF-8 byte budget trims secondary metros first while preserving dashboard_url
    md_tight = payload.build_compact_markdown(max_bytes=520)
    assert len(md_tight.encode("utf-8")) <= 520
    assert url in md_tight

    txt_tight = payload.build_compact_text(max_bytes=480)
    assert len(txt_tight.encode("utf-8")) <= 480
    assert url in txt_tight


def test_wecom_feishu_discord_slack_generic_channels(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict[str, Any]] = []

    def fake_post(url: str, data: Any = None, headers: Any = None, params: Any = None, timeout: int = 15) -> FakeResponse:
        captured.append({"url": url, "data": data, "headers": headers or {}, "params": params})
        return FakeResponse(status_code=200, json_data={"errcode": 0, "code": 0})

    monkeypatch.setattr(requests, "post", fake_post)
    payload = AlertPayload.from_latest_doc(_make_sample_doc(), "escalated", dashboard_url="https://demo.io/app")

    # 1. WeCom
    wecom = WeComNotifier()
    res_wc = wecom.send(payload, {"NOTIFY_WECOM_WEBHOOK": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=abc"})
    assert res_wc["sent"] is True
    wc_raw = captured[0]["data"]
    assert isinstance(wc_raw, bytes)
    assert "application/json; charset=utf-8" in captured[0]["headers"]["Content-Type"]
    wc_body = json.loads(wc_raw.decode("utf-8"))
    assert wc_body["msgtype"] == "markdown"
    assert len(wc_body["markdown"]["content"].encode("utf-8")) <= 3800
    assert '<font color="warning">' in wc_body["markdown"]["content"]

    # 2. Feishu Schema 2.0
    feishu = FeishuNotifier()
    res_fs = feishu.send(payload, {"NOTIFY_FEISHU_WEBHOOK": "https://open.feishu.cn/open-apis/bot/v2/hook/xyz"})
    assert res_fs["sent"] is True
    fs_body = json.loads(captured[1]["data"].decode("utf-8"))
    assert fs_body["msg_type"] == "interactive"
    assert fs_body["card"]["schema"] == "2.0"
    assert fs_body["card"]["header"]["template"] == "red"
    assert any(el.get("tag") == "button" for el in fs_body["card"]["body"]["elements"])

    # 3. Discord Embed
    discord = DiscordNotifier()
    res_dc = discord.send(payload, {"NOTIFY_DISCORD_WEBHOOK": "https://discord.com/api/webhooks/1/tok"})
    assert res_dc["sent"] is True
    dc_body = json.loads(captured[2]["data"].decode("utf-8"))
    embed = dc_body["embeds"][0]
    assert embed["color"] == 0xDC2626
    assert embed["url"] == "https://demo.io/app"
    assert len(embed["fields"]) >= 4

    # 4. Slack Block Kit
    slack = SlackNotifier()
    res_sl = slack.send(payload, {"NOTIFY_SLACK_WEBHOOK": "https://hooks.slack.com/services/T/B/X"})
    assert res_sl["sent"] is True
    sl_body = json.loads(captured[3]["data"].decode("utf-8"))
    block_types = [b["type"] for b in sl_body["blocks"]]
    assert block_types == ["header", "section", "actions"]

    # 5. Generic Webhook
    gw = GenericWebhookNotifier()
    res_gw = gw.send(payload, {"NOTIFY_WEBHOOK_URL": "https://hooks.example.com/ingest"})
    assert res_gw["sent"] is True
    gw_body = json.loads(captured[4]["data"].decode("utf-8"))
    assert gw_body["ad_index"] == 76
    assert gw_body["ad_index_delta"] == 22


def test_resend_telegram_dingtalk_bark_channels(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[dict[str, Any]] = []

    def fake_post(url: str, data: Any = None, headers: Any = None, params: Any = None, timeout: int = 15) -> FakeResponse:
        captured.append({"url": url, "data": data, "headers": headers or {}})
        return FakeResponse(status_code=200, json_data={"ok": True, "errcode": 0, "code": 200, "id": "re_123"})

    monkeypatch.setattr(requests, "post", fake_post)
    payload = AlertPayload.from_latest_doc(_make_sample_doc(), "escalated", dashboard_url="https://demo.io/app")

    # 6. Resend Email (falls back to MAIL_TO when NOTIFY_RESEND_TO unset)
    resend = ResendEmailNotifier()
    assert resend.is_configured({"NOTIFY_RESEND_API_KEY": "re_test_key", "MAIL_TO": "ops@example.com"})
    res_rs = resend.send(
        payload,
        {"NOTIFY_RESEND_API_KEY": "re_test_key", "MAIL_TO": "a@example.com, b@example.com"},
    )
    assert res_rs["sent"] is True
    assert captured[0]["url"] == "https://api.resend.com/emails"
    assert captured[0]["headers"]["Authorization"] == "Bearer re_test_key"
    rs_body = json.loads(captured[0]["data"].decode("utf-8"))
    assert rs_body["from"] == "US Flood Radar <onboarding@resend.dev>"
    assert rs_body["to"] == ["a@example.com", "b@example.com"]
    assert rs_body["html"] == payload.html_body
    assert rs_body["text"] == payload.text_body

    # 7. Telegram HTML escaped + inline keyboard
    tg = TelegramNotifier()
    res_tg = tg.send(
        payload,
        {"NOTIFY_TELEGRAM_TOKEN": "123456:ABCDEF_SECRET", "NOTIFY_TELEGRAM_CHAT_ID": "-100999"},
    )
    assert res_tg["sent"] is True
    tg_body = json.loads(captured[1]["data"].decode("utf-8"))
    assert tg_body["parse_mode"] == "HTML"
    assert len(tg_body["text"]) <= 3900
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in tg_body["text"]
    assert "<script>" not in tg_body["text"]
    assert tg_body["reply_markup"]["inline_keyboard"][0][0]["url"] == "https://demo.io/app"

    # 8. DingTalk HMAC-SHA256 signing + ActionCard
    signed_url = sign_dingtalk_webhook(
        "https://oapi.dingtalk.com/robot/send?access_token=tok123",
        "SEC_my_secret",
        timestamp_ms=1700000000000,
    )
    parsed = urllib.parse.urlparse(signed_url)
    qs = urllib.parse.parse_qs(parsed.query)
    assert qs["timestamp"] == ["1700000000000"]
    assert qs["sign"] and len(qs["sign"][0]) > 20

    dt = DingTalkNotifier()
    res_dt = dt.send(
        payload,
        {
            "NOTIFY_DINGTALK_WEBHOOK": "https://oapi.dingtalk.com/robot/send?access_token=tok123",
            "NOTIFY_DINGTALK_SECRET": "SEC_my_secret",
        },
    )
    assert res_dt["sent"] is True
    assert "timestamp=" in captured[2]["url"] and "sign=" in captured[2]["url"]
    dt_body = json.loads(captured[2]["data"].decode("utf-8"))
    assert dt_body["msgtype"] == "actionCard"
    assert dt_body["actionCard"]["singleURL"] == "https://demo.io/app"

    # 9. Bark iOS timeSensitive
    bark = BarkNotifier()
    res_bk = bark.send(payload, {"NOTIFY_BARK_URL": "https://api.day.app/device_key_123"})
    assert res_bk["sent"] is True
    bk_body = json.loads(captured[3]["data"].decode("utf-8"))
    assert bk_body["level"] == "timeSensitive"
    assert bk_body["url"] == "https://demo.io/app"
    assert len(bk_body["body"].encode("utf-8")) <= 3500


def test_ntfy_rfc2047_headers_and_429_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts: list[dict[str, Any]] = []
    slept: list[float] = []

    def fake_post(url: str, data: Any = None, headers: Any = None, params: Any = None, timeout: int = 15) -> FakeResponse:
        attempts.append({"url": url, "data": data, "headers": headers or {}})
        if len(attempts) == 1:
            return FakeResponse(status_code=429, headers={"Retry-After": "0.1"})
        return FakeResponse(status_code=200, text="ok")

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr("src.notify.channels.base.time.sleep", lambda s: slept.append(s))

    payload = AlertPayload.from_latest_doc(_make_sample_doc(), "escalated", dashboard_url="https://demo.io/app")
    ntfy = NtfyNotifier()
    res = ntfy.send(payload, {"NOTIFY_NTFY_URL": "https://ntfy.sh/my-private-topic"})

    assert res["sent"] is True
    assert res["status_code"] == 200
    assert len(attempts) == 2
    assert slept == [0.1]
    headers = attempts[0]["headers"]
    # Title must be pure ASCII (RFC2047 encoded)
    headers["Title"].encode("ascii")
    assert headers["Priority"] == "5"
    assert headers["Markdown"] == "yes"
    assert headers["Click"] == "https://demo.io/app"
    assert len(attempts[0]["data"]) <= 3600


def test_smtp_email_notifier_wraps_mailer(monkeypatch: pytest.MonkeyPatch) -> None:
    sent_records: list[dict[str, Any]] = []

    class FakeSMTPSSL:
        def __init__(self, host: str, port: int, timeout: int = 30) -> None:
            self.rec = {"host": host, "port": port}
            sent_records.append(self.rec)

        def __enter__(self) -> FakeSMTPSSL:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def login(self, user: str, password: str) -> None:
            self.rec["user"] = user

        def sendmail(self, mail_from: str, mail_to: list[str], msg: str) -> None:
            self.rec["mail_to"] = mail_to

    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSMTPSSL)

    payload = AlertPayload.from_latest_doc(_make_sample_doc(), "escalated", dashboard_url="https://demo.io/app")
    smtp_ch = SmtpEmailNotifier()
    env = {
        "SMTP_PROVIDER": "qq",
        "SMTP_USER": "bot@qq.com",
        "SMTP_PASS": "secret_pass",
        "MAIL_TO": "ops@qq.com",
    }
    assert smtp_ch.is_configured(env) is True
    res = smtp_ch.send(payload, env)
    assert res["sent"] is True
    assert sent_records[0]["host"] == "smtp.qq.com"
    assert sent_records[0]["mail_to"] == ["ops@qq.com"]


def test_dispatcher_zero_channels_graceful_skip() -> None:
    payload = AlertPayload.from_latest_doc(_make_sample_doc(), "escalated")
    dispatcher = NotificationDispatcher()
    out = dispatcher.dispatch(payload, env={})
    assert out == {
        "configured_count": 0,
        "sent_count": 0,
        "sent": False,
        "results": [],
        "skipped_reason": "no_channels_configured",
    }


def test_dispatcher_single_channel_fault_isolation() -> None:
    class FailingNotifier(BaseNotifier):
        name = "broken_channel"

        def is_configured(self, env: dict[str, str]) -> bool:
            return True

        def send(self, payload: AlertPayload, env: dict[str, str]) -> dict[str, Any]:
            raise RuntimeError("simulated network meltdown")

    class HealthyNotifier(BaseNotifier):
        name = "healthy_channel"

        def is_configured(self, env: dict[str, str]) -> bool:
            return True

        def send(self, payload: AlertPayload, env: dict[str, str]) -> dict[str, Any]:
            return self.make_result(sent=True, status_code=200)

    payload = AlertPayload.from_latest_doc(_make_sample_doc(), "escalated")
    dispatcher = NotificationDispatcher(channels=[FailingNotifier(), HealthyNotifier()])
    out = dispatcher.dispatch(payload, env={})

    assert out["configured_count"] == 2
    assert out["sent_count"] == 1
    assert out["sent"] is True
    assert out["skipped_reason"] is None
    assert out["results"][0]["channel"] == "broken_channel"
    assert out["results"][0]["sent"] is False
    assert "RuntimeError" in (out["results"][0]["error"] or "")
    assert out["results"][1]["channel"] == "healthy_channel"
    assert out["results"][1]["sent"] is True


def test_secret_redaction_and_wecom_3800_byte_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom_post(url: str, **kwargs: Any) -> Any:
        raise requests.ConnectionError(f"failed connecting to {url}")

    monkeypatch.setattr(requests, "post", boom_post)
    monkeypatch.setattr("src.notify.channels.base.time.sleep", lambda _: None)

    doc = _make_sample_doc(metro_count=6)
    doc["brief"]["ad_action"] = "超长防汛加投建议内容测试" * 400
    payload = AlertPayload.from_latest_doc(doc, "escalated", dashboard_url="https://demo.io/app")

    tg = TelegramNotifier()
    secret_token = "999888777:SUPER_SECRET_BOT_TOKEN"
    res = tg.send(payload, {"NOTIFY_TELEGRAM_TOKEN": secret_token, "NOTIFY_TELEGRAM_CHAT_ID": "12345"})
    assert res["sent"] is False
    assert secret_token not in (res["error"] or "")

    # Verify WeCom strictly stays <= 3800 UTF-8 bytes and preserves dashboard_url even with massive Chinese content
    captured: list[bytes] = []

    def ok_post(url: str, data: Any = None, **kwargs: Any) -> FakeResponse:
        captured.append(data)
        return FakeResponse(status_code=200, json_data={"errcode": 0})

    monkeypatch.setattr(requests, "post", ok_post)
    wc = WeComNotifier()
    wc_res = wc.send(payload, {"NOTIFY_WECOM_WEBHOOK": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=k1"})
    assert wc_res["sent"] is True
    content = json.loads(captured[0].decode("utf-8"))["markdown"]["content"]
    assert len(content.encode("utf-8")) <= 3800
    assert "https://demo.io/app" in content

