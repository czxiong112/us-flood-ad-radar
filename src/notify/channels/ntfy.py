"""ntfy.sh / self-hosted ntfy Markdown push notifier with RFC2047 ASCII-safe headers."""

from __future__ import annotations

from email.header import Header
from typing import Any, Mapping

from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload

NTFY_MAX_BYTES = 3600

NTFY_PRIORITIES = {
    "RED": "5",
    "YELLOW": "4",
    "GREEN": "3",
}

NTFY_TAGS = {
    "RED": "rotating_light,ocean",
    "YELLOW": "warning,umbrella",
    "GREEN": "white_check_mark",
}


def encode_rfc2047_header(value: str) -> str:
    """Encode non-ASCII header values into single-line ASCII RFC2047 format."""
    try:
        value.encode("ascii")
        return value
    except UnicodeEncodeError:
        return Header(value, "utf-8", maxlinelen=1000).encode().replace("\n ", " ")


class NtfyNotifier(BaseNotifier):
    """Send Markdown notifications to ntfy topic URL with 429 retry support."""

    name = "ntfy"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool((env.get("NOTIFY_NTFY_URL") or "").strip())

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        ntfy_url = (env.get("NOTIFY_NTFY_URL") or "").strip()
        if not ntfy_url:
            return self.make_result(sent=False, error="missing_ntfy_url")

        md_bytes = payload.build_compact_markdown(max_bytes=NTFY_MAX_BYTES).encode("utf-8")
        headers: dict[str, str] = {
            "Title": encode_rfc2047_header(payload.subject),
            "Priority": NTFY_PRIORITIES.get(payload.level, "3"),
            "Tags": NTFY_TAGS.get(payload.level, "white_check_mark"),
            "Markdown": "yes",
            "Content-Type": "text/markdown; charset=utf-8",
        }
        if payload.dashboard_url:
            headers["Click"] = payload.dashboard_url

        try:
            resp = self.post_with_retry(ntfy_url, data=md_bytes, headers=headers)
            ok = 200 <= resp.status_code < 300
            err = None if ok else f"http_{resp.status_code}"
            return self.make_result(sent=ok, status_code=resp.status_code, error=err)
        except Exception as exc:
            return self.make_result(
                sent=False,
                error=sanitize_error_message(f"{type(exc).__name__}: {exc}", [ntfy_url]),
            )
