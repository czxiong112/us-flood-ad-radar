"""Canonical notification payload model and UTF-8 byte-accurate formatters."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from src.mailer import (
    _build_subject,
    _format_delta_arrow,
    _format_delta_paren,
    _format_reasons,
    _get_summary_counts,
    _get_top_metros_for_display,
    _metro_level,
    _short_city_name,
    render_email_html,
    render_email_text,
    resolve_diff,
)

JSON_UTF8_HEADERS: dict[str, str] = {
    "Content-Type": "application/json; charset=utf-8",
}


def serialize_json_utf8(body: Any) -> bytes:
    """Serialize payload with ensure_ascii=False so Chinese text does not bloat 3x."""
    return json.dumps(body, ensure_ascii=False).encode("utf-8")


def truncate_utf8_bytes(text: str, max_bytes: int, suffix: str = "...") -> str:
    """Truncate text so its UTF-8 byte length is strictly <= max_bytes without splitting codepoints."""
    if max_bytes <= 0:
        return ""
    raw = text.encode("utf-8")
    if len(raw) <= max_bytes:
        return text

    suffix_bytes = suffix.encode("utf-8")
    if len(suffix_bytes) >= max_bytes:
        return raw[:max_bytes].decode("utf-8", errors="ignore")

    budget = max_bytes - len(suffix_bytes)
    trimmed = raw[:budget].decode("utf-8", errors="ignore").rstrip()
    return trimmed + suffix


def _format_diff_line(diff: dict[str, Any]) -> str:
    """Build a compact single-line summary of the 4-quadrant diff."""
    if not diff or not diff.get("has_prev"):
        return ""
    parts: list[str] = []
    delta = diff.get("ad_index_delta")
    if delta is not None:
        arrow = _format_delta_arrow(delta) or "持平"
        parts.append(f"指数{arrow}")

    new_items = diff.get("newly_entered") or []
    esc_items = diff.get("escalated") or []
    cool_items = diff.get("cooled_down") or []

    if new_items:
        names = "、".join(_short_city_name(x.get("name_zh") or x.get("id") or "") for x in new_items[:3])
        parts.append(f"新入:{names}")
    if esc_items:
        names = "、".join(_short_city_name(x.get("name_zh") or x.get("id") or "") for x in esc_items[:3])
        parts.append(f"升级:{names}")
    if cool_items:
        names = "、".join(_short_city_name(x.get("name_zh") or x.get("id") or "") for x in cool_items[:3])
        parts.append(f"降温可回调:{names}")
    return " | ".join(parts)


@dataclass
class AlertPayload:
    """Unified alert payload shared across all notification channels."""

    level: str
    ad_index: int
    ad_index_delta: int | None
    reason: str
    subject: str
    headline: str
    ad_action: str
    window_analysis: str
    risk_notes: str
    affected_metro_count: int
    affected_pop_millions: float
    top_metros: list[dict[str, Any]] = field(default_factory=list)
    diff: dict[str, Any] = field(default_factory=dict)
    dashboard_url: str = ""
    generated_at_bjt: str = "-"
    generated_at_et: str = "-"
    html_body: str = ""
    text_body: str = ""

    @classmethod
    def from_latest_doc(
        cls,
        latest_doc: dict[str, Any],
        reason: str,
        dashboard_url: str = "",
        diff: dict[str, Any] | None = None,
        html_body: str = "",
        text_body: str = "",
        prev_state: dict[str, Any] | None = None,
    ) -> AlertPayload:
        """Build a canonical AlertPayload from a latest.json document."""
        signal = latest_doc.get("signal") or {}
        brief = latest_doc.get("brief") or latest_doc.get("ai_brief") or {}

        level = str(signal.get("level") or "GREEN").upper()
        ad_index = int(signal.get("ad_index") or 0)
        resolved_diff = resolve_diff(latest_doc, prev_state=prev_state, diff=diff)
        ad_index_delta = resolved_diff.get("ad_index_delta")
        metro_deltas = resolved_diff.get("metro_deltas") or {}

        affected_count, affected_pop = _get_summary_counts(latest_doc)
        clean_url = (dashboard_url or "").strip()
        subject = _build_subject(latest_doc, reason, diff=resolved_diff)

        top_raw = _get_top_metros_for_display(latest_doc, limit=5)
        top_metros: list[dict[str, Any]] = []
        for metro in top_raw:
            mid = str(metro.get("id") or metro.get("name_en") or metro.get("name_zh") or "")
            top_metros.append(
                {
                    "id": mid,
                    "name_zh": str(metro.get("name_zh") or metro.get("name_en") or mid or "-"),
                    "state": str(metro.get("state") or ""),
                    "region": str(metro.get("region") or ""),
                    "pop_millions": float(metro.get("pop_millions") or 0),
                    "score": int(round(float(metro.get("score") or 0))),
                    "level": _metro_level(metro),
                    "delta": metro_deltas.get(mid),
                    "signals_text": _format_reasons(metro),
                }
            )

        headline = str(brief.get("headline") or signal.get("headline") or "NOAA 气象广告监测简报")
        ad_action = str(brief.get("ad_action") or "请结合库存深度动态调整广告预算。")
        window_analysis = str(brief.get("window_analysis") or "请关注未来 1–7 天区域降水与风暴演变。")
        risk_notes = str(brief.get("risk_notes") or "灾害期间严守 Price Gouging 稳价与 FBM 履约红线。")

        rendered_html = html_body or render_email_html(
            latest_doc,
            reason,
            dashboard_url=clean_url,
            diff=resolved_diff,
        )
        rendered_text = text_body or render_email_text(
            latest_doc,
            reason,
            dashboard_url=clean_url,
            diff=resolved_diff,
        )

        return cls(
            level=level,
            ad_index=ad_index,
            ad_index_delta=ad_index_delta,
            reason=reason,
            subject=subject,
            headline=headline,
            ad_action=ad_action,
            window_analysis=window_analysis,
            risk_notes=risk_notes,
            affected_metro_count=affected_count,
            affected_pop_millions=affected_pop,
            top_metros=top_metros,
            diff=resolved_diff,
            dashboard_url=clean_url,
            generated_at_bjt=str(latest_doc.get("generated_at_bjt") or "-"),
            generated_at_et=str(latest_doc.get("generated_at_et") or "-"),
            html_body=rendered_html,
            text_body=rendered_text,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize structured alert metadata for generic JSON webhooks."""
        return {
            "level": self.level,
            "ad_index": self.ad_index,
            "ad_index_delta": self.ad_index_delta,
            "reason": self.reason,
            "subject": self.subject,
            "headline": self.headline,
            "ad_action": self.ad_action,
            "window_analysis": self.window_analysis,
            "risk_notes": self.risk_notes,
            "affected_metro_count": self.affected_metro_count,
            "affected_pop_millions": self.affected_pop_millions,
            "top_metros": self.top_metros,
            "diff": self.diff,
            "dashboard_url": self.dashboard_url,
            "generated_at_bjt": self.generated_at_bjt,
            "generated_at_et": self.generated_at_et,
        }

    def _compose_with_budget(
        self,
        *,
        markdown: bool,
        max_bytes: int,
    ) -> str:
        """Assemble markdown or plain text trimming secondary metros first while preserving dashboard_url."""
        delta_paren = _format_delta_paren(self.ad_index_delta)
        diff_summary = _format_diff_line(self.diff)
        footer = ""
        if self.dashboard_url:
            footer = (
                f"\n\n[打开交互看板]({self.dashboard_url})"
                if markdown
                else f"\n\n看板: {self.dashboard_url}"
            )

        footer_bytes = len(footer.encode("utf-8"))
        if footer_bytes >= max_bytes:
            return truncate_utf8_bytes(footer.strip(), max_bytes, suffix="")

        body_budget = max_bytes - footer_bytes

        def _render_body(metro_limit: int, action_limit: int, include_window: bool, include_guardrail: bool) -> str:
            lines: list[str] = []
            if markdown:
                lines.append(f"**{self.subject}**")
                lines.append(
                    f"> 指数: **{self.ad_index}/100{delta_paren}** | "
                    f"受影响: **{self.affected_metro_count}城** (约{self.affected_pop_millions}M人口)"
                )
            else:
                lines.append(self.subject)
                lines.append(
                    f"指数: {self.ad_index}/100{delta_paren} | "
                    f"受影响: {self.affected_metro_count}城 (约{self.affected_pop_millions}M人口)"
                )

            if diff_summary:
                lines.append(f"**变化(Diff):** {diff_summary}" if markdown else f"变化(Diff): {diff_summary}")

            lines.append(f"**核心结论:** {self.headline}" if markdown else f"核心结论: {self.headline}")

            action_text = self.ad_action if len(self.ad_action) <= action_limit else (self.ad_action[:action_limit].rstrip() + "…")
            if action_text:
                lines.append(f"**投放建议:** {action_text}" if markdown else f"投放建议: {action_text}")

            if include_window and self.window_analysis:
                win_text = self.window_analysis[:180] + ("…" if len(self.window_analysis) > 180 else "")
                lines.append(f"**窗口:** {win_text}" if markdown else f"窗口: {win_text}")

            if metro_limit > 0 and self.top_metros:
                lines.append("**重点都市圈:**" if markdown else "重点都市圈:")
                for m in self.top_metros[:metro_limit]:
                    m_delta = _format_delta_arrow(m.get("delta"))
                    d_part = f" {m_delta}" if m_delta else ""
                    st = f", {m['state']}" if m.get("state") else ""
                    sig = str(m.get("signals_text") or "")
                    if len(sig) > 80:
                        sig = sig[:79].rstrip() + "…"
                    lines.append(
                        f"- {m['name_zh']}{st} ({m['score']}分{d_part} · {m['pop_millions']:.1f}M): {sig}"
                    )

            if include_guardrail:
                guard = "合规红线: 严守 Price Gouging 10%-20% 限涨与 Repricer 锁价，灾区 FBM 防 LSR。"
                lines.append(f"*{guard}*" if markdown else guard)

            lines.append(f"BJT {self.generated_at_bjt} | ET {self.generated_at_et}")
            return "\n".join(lines)

        # Progressive trimming: secondary metros first, then secondary sections
        metro_counts = list(range(len(self.top_metros), -1, -1))
        for count in metro_counts:
            candidate = _render_body(count, action_limit=260, include_window=True, include_guardrail=True)
            if len(candidate.encode("utf-8")) <= body_budget:
                return candidate + footer

        for action_lim, inc_win, inc_guard in (
            (160, False, True),
            (100, False, False),
            (60, False, False),
        ):
            candidate = _render_body(0, action_limit=action_lim, include_window=inc_win, include_guardrail=inc_guard)
            if len(candidate.encode("utf-8")) <= body_budget:
                return candidate + footer

        fallback_body = _render_body(0, action_limit=60, include_window=False, include_guardrail=False)
        return truncate_utf8_bytes(fallback_body, body_budget) + footer

    def build_compact_markdown(self, max_bytes: int = 3600) -> str:
        """Build UTF-8 byte-safe compact markdown preserving dashboard_url at the bottom."""
        return self._compose_with_budget(markdown=True, max_bytes=max_bytes)

    def build_compact_text(self, max_bytes: int = 3400) -> str:
        """Build UTF-8 byte-safe compact plain text preserving dashboard_url at the bottom."""
        return self._compose_with_budget(markdown=False, max_bytes=max_bytes)
