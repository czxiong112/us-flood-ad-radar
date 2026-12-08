"""Generic JSON webhook notifier (Zapier / Make / n8n / custom backend)."""

from __future__ import annotations

from typing import Any, Mapping

from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload


class GenericWebhookNotifier(BaseNotifier):
    """POST canonical structured AlertPayload JSON to any HTTP webhook URL."""

    name = "generic_webhook"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool((env.get("NOTIFY_WEBHOOK_URL") or "").strip())

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        webhook = (env.get("NOTIFY_WEBHOOK_URL") or "").strip()
        if not webhook:
            return self.make_result(sent=False, error="missing_webhook_url")

        try:
            resp = self.post_with_retry(webhook, json_body=payload.to_dict())
            ok = 200 <= resp.status_code < 300
            err = None if ok else f"http_{resp.status_code}"
            return self.make_result(sent=ok, status_code=resp.status_code, error=err)
        except Exception as exc:
            return self.make_result(
                sent=False,
                error=sanitize_error_message(f"{type(exc).__name__}: {exc}", [webhook]),
            )
