"""WeCom (企业微信群机器人) Markdown webhook notifier."""

from __future__ import annotations

from typing import Any, Mapping

from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload, truncate_utf8_bytes

WECOM_MAX_BYTES = 3800


def _build_wecom_markdown(payload: AlertPayload) -> str:
    color = "warning" if payload.level in {"RED", "YELLOW"} else "info"
    compact = payload.build_compact_markdown(max_bytes=WECOM_MAX_BYTES - 240)
    lines = compact.splitlines()
    if lines:
        lines[0] = f'### <font color="{color}">{payload.subject}</font>'
    if lines and lines[-1].startswith("BJT "):
        lines[-1] = f'<font color="comment">{lines[-1]}</font>'
    content = "\n".join(lines)

    if len(content.encode("utf-8")) <= WECOM_MAX_BYTES:
        return content

    footer = f"\n\n[打开交互看板]({payload.dashboard_url})" if payload.dashboard_url else ""
    footer_bytes = len(footer.encode("utf-8"))
    body_budget = max(0, WECOM_MAX_BYTES - footer_bytes)
    stripped = content.replace(footer, "") if footer else content
    return truncate_utf8_bytes(stripped, body_budget) + footer


class WeComNotifier(BaseNotifier):
    """Send UTF-8 safe Markdown alert cards to WeCom group bot webhook."""

    name = "wecom"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool((env.get("NOTIFY_WECOM_WEBHOOK") or "").strip())

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        webhook = (env.get("NOTIFY_WECOM_WEBHOOK") or "").strip()
        if not webhook:
            return self.make_result(sent=False, error="missing_wecom_webhook")

        content = _build_wecom_markdown(payload)
        body = {
            "msgtype": "markdown",
            "markdown": {"content": content},
        }
        try:
            resp = self.post_with_retry(webhook, json_body=body)
            ok = 200 <= resp.status_code < 300
            err: str | None = None
            if ok:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and data.get("errcode", 0) != 0:
                        ok = False
                        err = f"wecom_errcode_{data.get('errcode')}: {data.get('errmsg', '')}"
                except ValueError:
                    pass
            else:
                err = f"http_{resp.status_code}"
            return self.make_result(sent=ok, status_code=resp.status_code, error=err)
        except Exception as exc:
            return self.make_result(
                sent=False,
                error=sanitize_error_message(f"{type(exc).__name__}: {exc}", [webhook]),
            )
