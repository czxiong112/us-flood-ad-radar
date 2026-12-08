"""Multi-channel notification dispatcher with per-channel fault isolation."""

from __future__ import annotations

import os
from typing import Any, Mapping, Sequence

from src.notify.channels import BaseNotifier, build_default_channels
from src.notify.models import AlertPayload


class NotificationDispatcher:
    """Broadcast an AlertPayload to all configured channels with strict fault isolation."""

    def __init__(self, channels: Sequence[BaseNotifier] | None = None) -> None:
        self.channels: list[BaseNotifier] = (
            list(channels) if channels is not None else build_default_channels()
        )

    def get_configured_channels(self, env: Mapping[str, str] | None = None) -> list[BaseNotifier]:
        """Return subset of registered channels configured in env."""
        source = os.environ if env is None else env
        configured: list[BaseNotifier] = []
        for channel in self.channels:
            try:
                if channel.is_configured(source):
                    configured.append(channel)
            except Exception:
                continue
        return configured

    def dispatch(
        self,
        payload: AlertPayload,
        env: Mapping[str, str] | None = None,
    ) -> dict[str, Any]:
        """Send payload to every configured channel without allowing one failure to block others."""
        source = os.environ if env is None else env
        configured = self.get_configured_channels(source)

        if not configured:
            return {
                "configured_count": 0,
                "sent_count": 0,
                "sent": False,
                "results": [],
                "skipped_reason": "no_channels_configured",
            }

        results: list[dict[str, Any]] = []
        for channel in configured:
            try:
                res = channel.send(payload, source)
                if not isinstance(res, dict):
                    res = {
                        "channel": channel.name,
                        "sent": False,
                        "status_code": None,
                        "error": "invalid_channel_result",
                    }
                else:
                    res.setdefault("channel", channel.name)
                    res.setdefault("sent", False)
                    res.setdefault("status_code", None)
                    res.setdefault("error", None)
                results.append(res)
            except Exception as exc:
                results.append(
                    {
                        "channel": channel.name,
                        "sent": False,
                        "status_code": None,
                        "error": f"{type(exc).__name__}: {exc}",
                    }
                )

        sent_count = sum(1 for item in results if item.get("sent") is True)
        return {
            "configured_count": len(configured),
            "sent_count": sent_count,
            "sent": sent_count > 0,
            "results": results,
            "skipped_reason": None,
        }
