"""Discord Webhook rich embed notifier with HTTP 429 backoff."""

from __future__ import annotations

from typing import Any, Mapping

from src.mailer import _format_delta_arrow, _format_delta_paren, _short_city_name
from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload

DISCORD_COLORS = {
    "RED": 0xDC2626,
    "YELLOW": 0xD97706,
    "GREEN": 0x16A34A,
}


def _build_discord_fields(payload: AlertPayload) -> list[dict[str, Any]]:
    delta_paren = _format_delta_paren(payload.ad_index_delta)
    fields: list[dict[str, Any]] = [
        {
            "name": "广告热度指数",
            "value": f"**{payload.ad_index}/100** {delta_paren}".strip(),
            "inline": True,
        },
        {
            "name": "受影响都市圈",
            "value": f"**{payload.affected_metro_count} 城** (约 {payload.affected_pop_millions}M 人口)",
            "inline": True,
        },
    ]

    if payload.diff and payload.diff.get("has_prev"):
        diff_lines: list[str] = []
        new_items = payload.diff.get("newly_entered") or []
        esc_items = payload.diff.get("escalated") or []
        cool_items = payload.diff.get("cooled_down") or []
        if new_items:
            diff_lines.append(
                "🆕 新入: " + "、".join(_short_city_name(x.get("name_zh") or "") for x in new_items[:4])
            )
        if esc_items:
            diff_lines.append(
                "🔺 升级: " + "、".join(_short_city_name(x.get("name_zh") or "") for x in esc_items[:4])
            )
        if cool_items:
            diff_lines.append(
                "⬇️ 降温可回调: " + "、".join(_short_city_name(x.get("name_zh") or "") for x in cool_items[:4])
            )
        if diff_lines:
            fields.append(
                {
                    "name": "较上次通报变化 (Diff)",
                    "value": "\n".join(diff_lines)[:1024],
                    "inline": False,
                }
            )

    if payload.top_metros:
        metro_lines: list[str] = []
        for m in payload.top_metros[:5]:
            d_txt = _format_delta_arrow(m.get("delta"))
            d_part = f" {d_txt}" if d_txt else ""
            metro_lines.append(
                f"• **{m['name_zh']}, {m['state']}** `{m['score']}分{d_part}` ({m['pop_millions']:.1f}M) — {m['signals_text'][:80]}"
            )
        fields.append(
            {
                "name": "Top 受影响都市圈",
                "value": "\n".join(metro_lines)[:1024],
                "inline": False,
            }
        )

    fields.append(
        {
            "name": "投放操作与合规红线",
            "value": (
                f"{payload.ad_action[:650]}\n"
                "• **Price Gouging**: 限涨10%-20%并锁Repricer上限；灾区 FBM 防 LSR。"
            )[:1024],
            "inline": False,
        }
    )
    return fields


class DiscordNotifier(BaseNotifier):
    """Send rich embed cards to Discord webhook."""

    name = "discord"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool((env.get("NOTIFY_DISCORD_WEBHOOK") or "").strip())

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        webhook = (env.get("NOTIFY_DISCORD_WEBHOOK") or "").strip()
        if not webhook:
            return self.make_result(sent=False, error="missing_discord_webhook")

        embed: dict[str, Any] = {
            "title": payload.subject[:256],
            "description": payload.headline[:2048],
            "color": DISCORD_COLORS.get(payload.level, DISCORD_COLORS["GREEN"]),
            "fields": _build_discord_fields(payload),
            "footer": {
                "text": f"BJT {payload.generated_at_bjt} | ET {payload.generated_at_et}",
            },
        }
        if payload.dashboard_url:
            embed["url"] = payload.dashboard_url

        body = {
            "username": "US Flood Ad Radar",
            "embeds": [embed],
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
