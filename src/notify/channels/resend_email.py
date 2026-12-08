"""Resend REST API email notifier (1-secret modern email delivery)."""

from __future__ import annotations

from typing import Any, Mapping

from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload

RESEND_API_URL = "https://api.resend.com/emails"
DEFAULT_RESEND_FROM = "US Flood Radar <onboarding@resend.dev>"


def _resolve_recipients(env: Mapping[str, str]) -> list[str]:
    raw = (env.get("NOTIFY_RESEND_TO") or "").strip() or (env.get("MAIL_TO") or "").strip()
    return [addr.strip() for addr in raw.split(",") if addr.strip()]


class ResendEmailNotifier(BaseNotifier):
    """Send rich HTML + plain-text emails through Resend HTTPS API."""

    name = "resend_email"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        api_key = (env.get("NOTIFY_RESEND_API_KEY") or "").strip()
        return bool(api_key and _resolve_recipients(env))

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        api_key = (env.get("NOTIFY_RESEND_API_KEY") or "").strip()
        recipients = _resolve_recipients(env)
        if not api_key or not recipients:
            return self.make_result(sent=False, error="missing_resend_config")

        sender = (env.get("NOTIFY_RESEND_FROM") or "").strip() or DEFAULT_RESEND_FROM
        body = {
            "from": sender,
            "to": recipients,
            "subject": payload.subject,
            "html": payload.html_body,
            "text": payload.text_body,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json; charset=utf-8",
        }

        try:
            resp = self.post_with_retry(RESEND_API_URL, json_body=body, headers=headers)
            ok = 200 <= resp.status_code < 300
            err = None if ok else f"http_{resp.status_code}"
            return self.make_result(sent=ok, status_code=resp.status_code, error=err)
        except Exception as exc:
            return self.make_result(
                sent=False,
                error=sanitize_error_message(f"{type(exc).__name__}: {exc}", [api_key]),
            )
