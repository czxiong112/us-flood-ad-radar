"""Telegram Bot sendMessage notifier with HTML escaping and inline URL button."""

from __future__ import annotations

import html
from typing import Any, Mapping

from src.mailer import _format_delta_arrow, _format_delta_paren
from src.notify.channels.base import BaseNotifier, sanitize_error_message
from src.notify.models import AlertPayload, _format_diff_line

TELEGRAM_MAX_CHARS = 3900


def _build_telegram_html(payload: AlertPayload, max_chars: int = TELEGRAM_MAX_CHARS) -> str:
    """Build valid, HTML-escaped Telegram message strictly <= max_chars."""
    delta_paren = _format_delta_paren(payload.ad_index_delta)
    diff_line = _format_diff_line(payload.diff)

    def _render(metro_limit: int, action_limit: int) -> str:
        lines: list[str] = [
            f"<b>{html.escape(payload.subject)}</b>",
            f"指数: <b>{payload.ad_index}/100{html.escape(delta_paren)}</b> | "
            f"受影响: <b>{payload.affected_metro_count}城</b> (约{payload.affected_pop_millions}M)",
        ]
        if diff_line:
            lines.append(f"<b>变化(Diff):</b> {html.escape(diff_line)}")
        lines.append(f"<b>核心结论:</b> {html.escape(payload.headline)}")

        act = payload.ad_action
        if len(act) > action_limit:
            act = act[:action_limit].rstrip() + "…"
        if act:
            lines.append(f"<b>投放建议:</b> {html.escape(act)}")

        if metro_limit > 0 and payload.top_metros:
            lines.append("<b>重点都市圈:</b>")
            for m in payload.top_metros[:metro_limit]:
                d_txt = _format_delta_arrow(m.get("delta"))
                d_part = f" {d_txt}" if d_txt else ""
                st = f", {m['state']}" if m.get("state") else ""
                sig = str(m.get("signals_text") or "")[:90]
                lines.append(
                    f"• <b>{html.escape(m['name_zh'] + st)}</b> "
                    f"({m['score']}分{html.escape(d_part)} · {m['pop_millions']:.1f}M): {html.escape(sig)}"
                )

        lines.append("<i>合规红线: 严守 Price Gouging 10%-20% 限涨与 Repricer 锁价，灾区 FBM 防 LSR。</i>")
        lines.append(
            f"<code>BJT {html.escape(payload.generated_at_bjt)} | ET {html.escape(payload.generated_at_et)}</code>"
        )
        return "\n".join(lines)

    for count in range(len(payload.top_metros), -1, -1):
        candidate = _render(count, action_limit=450)
        if len(candidate) <= max_chars:
            return candidate

    for lim in (220, 120, 60):
        candidate = _render(0, action_limit=lim)
        if len(candidate) <= max_chars:
            return candidate

    # Final ultra-short safe HTML
    minimal = (
        f"<b>{html.escape(payload.subject[:120])}</b>\n"
        f"{html.escape(payload.headline[:200])}"
    )
    return minimal[:max_chars]


class TelegramNotifier(BaseNotifier):
    """Send HTML-formatted alert cards via Telegram Bot API."""

    name = "telegram"

    def is_configured(self, env: Mapping[str, str]) -> bool:
        return bool(
            (env.get("NOTIFY_TELEGRAM_TOKEN") or "").strip()
            and (env.get("NOTIFY_TELEGRAM_CHAT_ID") or "").strip()
        )

    def send(self, payload: AlertPayload, env: Mapping[str, str]) -> dict[str, Any]:
        token = (env.get("NOTIFY_TELEGRAM_TOKEN") or "").strip()
        chat_id = (env.get("NOTIFY_TELEGRAM_CHAT_ID") or "").strip()
        if not token or not chat_id:
            return self.make_result(sent=False, error="missing_telegram_config")

        url = f"https://api.telegram.org/bot{token}/sendMessage"
        body: dict[str, Any] = {
            "chat_id": chat_id,
            "text": _build_telegram_html(payload),
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if payload.dashboard_url:
            body["reply_markup"] = {
                "inline_keyboard": [
                    [{"text": "📊 打开浏览器交互看板", "url": payload.dashboard_url}]
                ]
            }

        try:
            resp = self.post_with_retry(url, json_body=body)
            ok = 200 <= resp.status_code < 300
            err: str | None = None
            if ok:
                try:
                    data = resp.json()
                    if isinstance(data, dict) and data.get("ok") is False:
                        ok = False
                        err = f"telegram_error: {data.get('description', 'unknown')}"
                except ValueError:
                    pass
            else:
                err = f"http_{resp.status_code}"
            return self.make_result(sent=ok, status_code=resp.status_code, error=err)
        except Exception as exc:
            return self.make_result(
                sent=False,
                error=sanitize_error_message(f"{type(exc).__name__}: {exc}", [token]),
            )
