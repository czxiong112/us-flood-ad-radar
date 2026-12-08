"""Base notification channel interface and shared HTTP retry helper (requests only)."""

from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Any, Callable, Mapping

import requests

from src.notify.models import AlertPayload, JSON_UTF8_HEADERS, serialize_json_utf8


def _parse_retry_after(value: str | None, default_delay: float, cap: float) -> float:
    """Parse HTTP Retry-After header safely, capping delay."""
    if not value:
        return min(default_delay, cap)
    try:
        parsed = float(value.strip())
        if parsed < 0:
            return 0.0
        return min(parsed, cap)
    except (ValueError, TypeError):
        return min(default_delay, cap)


def sanitize_error_message(message: str, secrets: list[str] | None = None) -> str:
    """Mask any known secret tokens/URLs before returning error text."""
    cleaned = str(message)
    for secret in secrets or []:
        if secret and len(secret) >= 6:
            cleaned = cleaned.replace(secret, "***")
    return cleaned


class BaseNotifier(ABC):
    """Abstract base class for zero-dependency notification channels."""

    name: str = "base"

    @abstractmethod
    def is_configured(self, env: Mapping[str, str]) -> bool:
        """Return True when required environment variables for this channel are set."""

    @abstractmethod
    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        """Deliver alert payload and return standardized result dict."""

    def make_result(
        self,
        *,
        sent: bool,
        status_code: int | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        return {
            "channel": self.name,
            "sent": sent,
            "status_code": status_code,
            "error": error,
        }

    def post_with_retry(
        self,
        url: str,
        *,
        json_body: Any = None,
        data: bytes | str | None = None,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
        timeout: int = 15,
        max_retries: int = 2,
        max_retry_after: float = 5.0,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> requests.Response:
        """POST with UTF-8 JSON encoding and lightweight HTTP 429 / 5xx retry backoff."""
        sleeper = time.sleep if sleep_fn is None else sleep_fn
        req_headers = dict(headers or {})
        req_data: bytes | str | None = data
        if json_body is not None:
            req_data = serialize_json_utf8(json_body)
            if not any(k.lower() == "content-type" for k in req_headers):
                req_headers.update(JSON_UTF8_HEADERS)

        last_response: requests.Response | None = None
        last_exc: Exception | None = None

        for attempt in range(max_retries + 1):
            try:
                response = requests.post(
                    url,
                    data=req_data,
                    headers=req_headers,
                    params=params,
                    timeout=timeout,
                )
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < max_retries:
                    delay = min(1.0 * (attempt + 1), max_retry_after)
                    if delay > 0:
                        sleeper(delay)
                    continue
                raise

            last_response = response
            if response.status_code == 429 and attempt < max_retries:
                delay = _parse_retry_after(
                    response.headers.get("Retry-After"),
                    default_delay=1.0 * (attempt + 1),
                    cap=max_retry_after,
                )
                if delay > 0:
                    sleeper(delay)
                continue

            if 500 <= response.status_code < 600 and attempt < max_retries:
                delay = min(1.0 * (attempt + 1), max_retry_after)
                if delay > 0:
                    sleeper(delay)
                continue

            return response

        if last_response is not None:
            return last_response
        assert last_exc is not None
        raise last_exc
