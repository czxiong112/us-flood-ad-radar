"""Feishu / Lark (飞书群机器人) Interactive Card Schema 2.0 notifier."""

from __future__ import annotations

from typing import Any, Mapping

from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload

FEISHU_HEADER_TEMPLATES = {
    "RED": "red",
    "YELLOW": "orange",
    "GREEN": "green",
}


class FeishuNotifier(BaseNotifier):
    """Send Feishu Interactive Card Schema 2.0 notifications."""

    name = "feishu"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool((env.get("NOTIFY_FEISHU_WEBHOOK") or "").strip())

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        webhook = (env.get("NOTIFY_FEISHU_WEBHOOK") or "").strip()
        if not webhook:
            return self.make_result(sent=False, error="missing_feishu_webhook")

        template = FEISHU_HEADER_TEMPLATES.get(payload.level, "green")
        md_content = payload.build_compact_markdown(max_bytes=3600)

        elements: list[dict[str, Any]] = [
            {
                "tag": "markdown",
                "content": md_content,
            }
        ]
        if payload.dashboard_url:
            elements.append(
                {
                    "tag": "button",
                    "text": {"tag": "plain_text", "content": "打开浏览器交互看板"},
                    "type": "primary",
                    "behaviors": [
                        {
                            "type": "open_url",
                            "default_url": payload.dashboard_url,
                        }
                    ],
                }
            )

        body = {
            "msg_type": "interactive",
            "card": {
                "schema": "2.0",
                "config": {"wide_screen_mode": True},
                "header": {
                    "template": template,
                    "title": {
                        "tag": "plain_text",
                        "content": payload.subject,
                    },
                },
                "body": {
                    "elements": elements,
                },
            },
        }

        try:
            resp = self.post_with_retry(webhook, json_body=body)
            ok = 200 <= resp.status_code < 300
            err: str | None = None
            if ok:
                try:
                    data = resp.json()
                    if isinstance(data, dict):
                        code = data.get("code", data.get("StatusCode", 0))
                        if code not in (0, None):
                            ok = False
                            err = f"feishu_code_{code}: {data.get('msg') or data.get('StatusMessage') or ''}"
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
