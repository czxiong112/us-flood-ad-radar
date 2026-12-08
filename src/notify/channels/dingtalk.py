"""DingTalk (钉钉群机器人) ActionCard notifier with optional HMAC-SHA256 signing."""

from __future__ import annotations

import base64
import hashlib
import hmac
import time
import urllib.parse
from typing import Any, Mapping

from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload

FALLBACK_NOAA_URL = "https://www.nhc.noaa.gov/"


def sign_dingtalk_webhook(webhook: str, secret: str, timestamp_ms: int | None = None) -> str:
    """Append DingTalk HMAC-SHA256 timestamp and sign query params to webhook URL."""
    ts = str(int(round(time.time() * 1000)) if timestamp_ms is None else int(timestamp_ms))
    string_to_sign = f"{ts}\n{secret}"
    hmac_code = hmac.new(
        secret.encode("utf-8"),
        string_to_sign.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).digest()
    sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
    sep = "&" if "?" in webhook else "?"
    return f"{webhook}{sep}timestamp={ts}&sign={sign}"


class DingTalkNotifier(BaseNotifier):
    """Send DingTalk ActionCard alerts with optional HMAC-SHA256 signature."""

    name = "dingtalk"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool((env.get("NOTIFY_DINGTALK_WEBHOOK") or "").strip())

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        webhook = (env.get("NOTIFY_DINGTALK_WEBHOOK") or "").strip()
        secret = (env.get("NOTIFY_DINGTALK_SECRET") or "").strip()
        if not webhook:
            return self.make_result(sent=False, error="missing_dingtalk_webhook")

        target_url = sign_dingtalk_webhook(webhook, secret) if secret else webhook
        md_text = payload.build_compact_markdown(max_bytes=3600)
        body = {
            "msgtype": "actionCard",
            "actionCard": {
                "title": payload.subject,
                "text": md_text,
                "btnOrientation": "0",
                "singleTitle": "打开浏览器交互看板",
                "singleURL": payload.dashboard_url or FALLBACK_NOAA_URL,
            },
        }

        try:
            resp = self.post_with_retry(target_url, json_body=body)
            ok = 200 <= resp.status_code < 300
            err: str | None = None
            if ok:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and data.get("errcode", 0) != 0:
                        ok = False
                        err = f"dingtalk_errcode_{data.get('errcode')}: {data.get('errmsg', '')}"
                except ValueError:
                    pass
            else:
                err = f"http_{resp.status_code}"
            return self.make_result(sent=ok, status_code=resp.status_code, error=err)
        except Exception as exc:
            return self.make_result(
                sent=False,
                error=sanitize_error_message(
                    f"{type(exc).__name__}: {exc}",
                    [webhook, secret, target_url],
                ),
            )
