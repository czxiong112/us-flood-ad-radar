"""Backward-compatible SMTP email channel wrapping src/mailer.py."""

from __future__ import annotations

from typing import Any, Mapping

from src.mailer import is_smtp_configured, resolve_smtp_config, send_mime_email
from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload


class SmtpEmailNotifier(BaseNotifier):
    """Deliver HTML + plain-text alert email via traditional SMTP SSL/STARTTLS."""

    name = "smtp_email"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        cfg = resolve_smtp_config(env)
        return is_smtp_configured(cfg)

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        cfg = resolve_smtp_config(env)
        if not is_smtp_configured(cfg):
            return self.make_result(sent=False, error="missing_smtp_config")

        try:
            send_mime_email(
                cfg,
                subject=payload.subject,
                text_body=payload.text_body,
                html_body=payload.html_body,
            )
            return self.make_result(sent=True, status_code=250, error=None)
        except Exception as exc:
            return self.make_result(
                sent=False,
                status_code=None,
                error=sanitize_error_message(
                    f"{type(exc).__name__}: {exc}",
                    [str(cfg.get("password") or "")],
                ),
            )
