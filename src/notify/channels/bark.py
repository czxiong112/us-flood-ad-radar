"""Bark (iOS) push notification channel."""

from __future__ import annotations

from typing import Any, Mapping

from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload

BARK_MAX_BYTES = 3500


class BarkNotifier(BaseNotifier):
    """Send time-sensitive iOS push alerts via Bark JSON POST endpoint."""

    name = "bark"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool((env.get("NOTIFY_BARK_URL") or "").strip())

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        bark_url = (env.get("NOTIFY_BARK_URL") or "").strip()
        if not bark_url:
            return self.make_result(sent=False, error="missing_bark_url")

        push_level = "timeSensitive" if payload.level in {"RED", "YELLOW"} else "active"
        body: dict[str, Any] = {
            "title": payload.subject,
            "body": payload.build_compact_text(max_bytes=BARK_MAX_BYTES),
            "level": push_level,
            "group": "US-Flood-Radar",
        }
        if payload.dashboard_url:
            body["url"] = payload.dashboard_url

        try:
            resp = self.post_with_retry(bark_url, json_body=body)
            ok = 200 <= resp.status_code < 300
            err: str | None = None
            if ok:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and data.get("code") not in (None, 200):
                        ok = False
                        err = f"bark_code_{data.get('code')}: {data.get('message', '')}"
                except ValueError:
                    pass
            else:
                err = f"http_{resp.status_code}"
            return self.make_result(sent=ok, status_code=resp.status_code, error=err)
        except Exception as exc:
            return self.make_result(
                sent=False,
                error=sanitize_error_message(f"{type(exc).__name__}: {exc}", [bark_url]),
            )
