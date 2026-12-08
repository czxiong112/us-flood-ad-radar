"""Slack Incoming Webhook Block Kit notifier."""

from __future__ import annotations

from typing import Any, Mapping

from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload


class SlackNotifier(BaseNotifier):
    """Send Slack Block Kit cards (header + mrkdwn section + actions button)."""

    name = "slack"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool((env.get("NOTIFY_SLACK_WEBHOOK") or "").strip())

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        webhook = (env.get("NOTIFY_SLACK_WEBHOOK") or "").strip()
        if not webhook:
            return self.make_result(sent=False, error="missing_slack_webhook")

        # Slack mrkdwn uses *bold* instead of **bold**; keep within Slack's 3000-char section limit
        mrkdwn_text = payload.build_compact_markdown(max_bytes=2800).replace("**", "*")
        if len(mrkdwn_text) > 2900:
            mrkdwn_text = mrkdwn_text[:2899] + "…"

        blocks: list[dict[str, Any]] = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": payload.subject[:150],
                    "emoji": True,
                },
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": mrkdwn_text,
                },
            },
        ]
        if payload.dashboard_url:
            blocks.append(
                {
                    "type": "actions",
                    "elements": [
                        {
                            "type": "button",
                            "text": {
                                "type": "plain_text",
                                "text": "打开浏览器交互看板",
                                "emoji": True,
                            },
                            "style": "primary",
                            "url": payload.dashboard_url,
                        }
                    ],
                }
            )

        body = {
            "text": payload.subject,
            "blocks": blocks,
        }

        try:
            resp = self.post_with_retry(webhook, json_body=body)
            ok = 200 <= resp.status_code < 300
            err = None if ok else f"http_{resp.status_code}"
            return self.make_result(sent=ok, status_code=resp.status_code, error=err)
        except Exception as exc:
            return self.make_result(
                sent=False,
                error=sanitize_error_message(f"{type(exc).__name__}: {exc}", [webhook]),
            )
