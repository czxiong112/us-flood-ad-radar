"""Multi-provider SMTP configuration, Strategy A alert debouncing, and email rendering."""

from __future__ import annotations

import html
import os
import smtplib
from datetime import datetime, timedelta, timezone
from email.header import Header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr
from typing import Any, Mapping

from src.config.settings import EMAIL_COOLDOWN_HOURS, REGION_LABELS_ZH, SMTP_PRESETS

LEVEL_RANK = {
    "GREEN": 0,
    "YELLOW": 1,
    "RED": 2,
}

LEVEL_STYLES = {
    "RED": {
        "label_zh": "红色警报 · 高优加投窗口",
        "bg": "#DC2626",
        "soft_bg": "#FEF2F2",
        "border": "#FECACA",
        "text": "#991B1B",
    },
    "YELLOW": {
        "label_zh": "黄色关注 · 备货预热窗口",
        "bg": "#D97706",
        "soft_bg": "#FFFBEB",
        "border": "#FDE68A",
        "text": "#92400E",
    },
    "GREEN": {
        "label_zh": "绿灯平稳 · 常态监控",
        "bg": "#16A34A",
        "soft_bg": "#F0FDF4",
        "border": "#BBF7D0",
        "text": "#166534",
    },
}

REASON_LABELS_ZH = {
    "forced": "手动强制触发测试",
    "escalated": "信号等级升级触发",
    "deescalated": "风险解除 / 信号回调通知",
    "new_major_metro": "新增 300万+ 人口核心都市圈进入预警",
    "cooldown_refresh": "持续预警满 24 小时周期刷新",
    "debounced": "防抖静默（同级且无新核心大城）",
    "green_quiet": "持续绿灯静默",
}


def resolve_smtp_config(env: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Resolve SMTP host, port, SSL/STARTTLS, and credentials from environment mapping."""
    source = os.environ if env is None else env
    provider = (source.get("SMTP_PROVIDER") or "").strip().lower()
    preset = SMTP_PRESETS.get(provider, {})

    host = (source.get("SMTP_HOST") or "").strip() or str(preset.get("host") or "")

    raw_port = (source.get("SMTP_PORT") or "").strip()
    if raw_port:
        try:
            port: int | None = int(raw_port)
        except ValueError:
            port = preset.get("port")
        use_ssl = port == 465 if port is not None else bool(preset.get("use_ssl", False))
    else:
        port = preset.get("port")
        if port is not None and "use_ssl" in preset:
            use_ssl = bool(preset["use_ssl"])
        else:
            use_ssl = port == 465

    user = (source.get("SMTP_USER") or "").strip()
    password = (source.get("SMTP_PASS") or "").strip()
    mail_from = (source.get("MAIL_FROM") or "").strip() or user
    raw_to = source.get("MAIL_TO") or ""
    mail_to = [addr.strip() for addr in raw_to.split(",") if addr.strip()]

    return {
        "provider": provider,
        "host": host,
        "port": port,
        "use_ssl": use_ssl,
        "user": user,
        "password": password,
        "mail_from": mail_from,
        "mail_to": mail_to,
    }


def _parse_utc_iso(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp string into a UTC-aware datetime, or None if invalid."""
    if not value or not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _extract_major_affected_ids(latest_doc: dict[str, Any]) -> list[str]:
    """Return identifiers of currently affected metros with score > 0 and pop >= 3.0M."""
    ids: list[str] = []
    for metro in latest_doc.get("metros") or []:
        if not isinstance(metro, dict):
            continue
        score = float(metro.get("score") or 0)
        pop = float(metro.get("pop_millions") or 0)
        if score > 0 and pop >= 3.0:
            key = metro.get("id") or metro.get("name_en") or metro.get("name_zh")
            if key:
                ids.append(str(key))
    return ids


def should_send_email(
    latest_doc: dict[str, Any],
    prev_state: dict[str, Any],
    force: bool = False,
    now_utc: datetime | None = None,
) -> tuple[bool, str]:
    """Evaluate Strategy A alert debouncing state machine."""
    if force:
        return True, "forced"

    prev_level = str((prev_state or {}).get("last_level") or "GREEN").upper()
    curr_level = str(((latest_doc.get("signal") or {}).get("level")) or "GREEN").upper()

    prev_rank = LEVEL_RANK.get(prev_level, 0)
    curr_rank = LEVEL_RANK.get(curr_level, 0)

    if curr_rank > prev_rank:
        return True, "escalated"

    if curr_level == "GREEN":
        if prev_rank > 0:
            return True, "deescalated"
        return False, "green_quiet"

    prev_top = {str(item) for item in ((prev_state or {}).get("last_top_metros") or []) if item}
    current_major_ids = _extract_major_affected_ids(latest_doc)
    if any(metro_id not in prev_top for metro_id in current_major_ids):
        return True, "new_major_metro"

    current_time = now_utc or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    else:
        current_time = current_time.astimezone(timezone.utc)

    last_email_dt = _parse_utc_iso((prev_state or {}).get("last_email_at"))
    if last_email_dt is None or (current_time - last_email_dt) >= timedelta(hours=EMAIL_COOLDOWN_HOURS):
        return True, "cooldown_refresh"

    return False, "debounced"


def _get_top_metros_for_display(latest_doc: dict[str, Any], limit: int = 8) -> list[dict[str, Any]]:
    """Return sorted affected metros for email tables."""
    affected = [
        m
        for m in (latest_doc.get("metros") or [])
        if isinstance(m, dict) and float(m.get("score") or 0) > 0
    ]
    affected.sort(
        key=lambda m: (float(m.get("score") or 0), float(m.get("pop_millions") or 0)),
        reverse=True,
    )
    return affected[:limit]


def _format_reasons(metro: dict[str, Any]) -> str:
    reasons = metro.get("reasons") or metro.get("triggers")
    if isinstance(reasons, list) and reasons:
        return "、".join(str(r) for r in reasons if str(r).strip()) or "气象信号叠加"
    if isinstance(reasons, str) and reasons.strip():
        return reasons.strip()
    signals = metro.get("signals")
    if isinstance(signals, list) and signals:
        parts = []
        for s in signals:
            if isinstance(s, dict):
                label = str(s.get("label") or "").strip()
                if label:
                    parts.append(label)
                else:
                    src = str(s.get("source") or "NOAA").strip()
                    sev = str(s.get("severity") or s.get("detail") or "").strip()
                    parts.append(f"{src}({sev})" if sev else src)
        if parts:
            return "、".join(parts)
    return "气象信号叠加"


def _source_label(source: str | None) -> str:
    mapping = {
        "gemini": "Gemini AI 商业解读",
        "gemini_ai": "Gemini AI 商业解读",
        "rules_only": "规则引擎简报（未配置 AI Key）",
        "rules_fallback": "规则引擎兜底简报（AI 降级）",
    }
    return mapping.get(str(source or ""), "规则引擎简报")


def render_email_html(latest_doc: dict[str, Any], reason: str, dashboard_url: str = "") -> str:
    """Render responsive Chinese HTML decision alert email for PC and mobile clients."""
    signal = latest_doc.get("signal") or {}
    brief = latest_doc.get("brief") or latest_doc.get("ai_brief") or {}
    summary = latest_doc.get("summary") or {}
    project = latest_doc.get("profile") or latest_doc.get("project") or {}

    level = str(signal.get("level") or "GREEN").upper()
    style = LEVEL_STYLES.get(level, LEVEL_STYLES["GREEN"])
    ad_index = int(signal.get("ad_index") or 0)
    reason_zh = REASON_LABELS_ZH.get(reason, reason)

    headline = str(brief.get("headline") or signal.get("headline") or "NOAA 气象广告监测简报")
    ad_action = str(brief.get("ad_action") or "请结合库存深度动态调整广告预算。")
    window_analysis = str(brief.get("window_analysis") or "请关注未来 1–7 天区域降水与风暴演变。")
    risk_notes = str(brief.get("risk_notes") or "请严格遵守平台稳价合规要求，防范物流延误风险。")
    highlights = [str(item) for item in (brief.get("noaa_highlights") or []) if str(item).strip()]

    generated_bjt = str(latest_doc.get("generated_at_bjt") or "-")
    generated_et = str(latest_doc.get("generated_at_et") or "-")
    generated_utc = str(latest_doc.get("generated_at_utc") or "-")
    affected_count = summary.get("affected_metros_count")
    affected_pop = summary.get("affected_pop_millions")
    top_metros = _get_top_metros_for_display(latest_doc, limit=8)

    if affected_count is None:
        affected_count = len(
            [m for m in (latest_doc.get("metros") or []) if float(m.get("score") or 0) > 0]
        )
    if affected_pop is None:
        affected_pop = round(
            sum(
                float(m.get("pop_millions") or 0)
                for m in (latest_doc.get("metros") or [])
                if float(m.get("score") or 0) > 0
            ),
            1,
        )

    deescalated_banner = ""
    if reason == "deescalated":
        deescalated_banner = (
            '<tr><td style="padding:14px 20px;background-color:#ECFDF5;'
            'border-bottom:1px solid #A7F3D0;color:#065F46;font-size:14px;line-height:1.6;">'
            '<strong>【风险解除回调提醒】</strong> 当前美国主要都市圈强降水与飓风风险已回落至安全水平，'
            '建议逐步回调此前加投的防汛应急词广告预算，回归常态 ROAS 管控。'
            "</td></tr>"
        )

    highlights_html = "".join(
        f'<li style="margin:4px 0;">{html.escape(item)}</li>' for item in highlights
    ) or '<li style="margin:4px 0;">当前无额外 NOAA 讨论要点。</li>'

    if top_metros:
        rows_html = ""
        for idx, metro in enumerate(top_metros):
            row_bg = "#FFFFFF" if idx % 2 == 0 else "#F8FAFC"
            region_zh = REGION_LABELS_ZH.get(str(metro.get("region") or ""), str(metro.get("region") or "-"))
            score_val = int(round(float(metro.get("score") or 0)))
            pop_val = float(metro.get("pop_millions") or 0)
            metro_name = str(metro.get("name_zh") or metro.get("name_en") or metro.get("id") or "-")
            state_code = str(metro.get("state") or "-")
            reasons_text = _format_reasons(metro)
            rows_html += (
                f'<tr style="background-color:{row_bg};">'
                f'<td style="padding:8px 10px;border-bottom:1px solid #E2E8F0;font-weight:600;color:#0F172A;">'
                f"{html.escape(metro_name)} ({html.escape(state_code)})"
                f'<div style="font-size:11px;font-weight:400;color:#64748B;">{html.escape(region_zh)}</div>'
                f"</td>"
                f'<td style="padding:8px 10px;border-bottom:1px solid #E2E8F0;text-align:center;color:#334155;">{pop_val:.1f}M</td>'
                f'<td style="padding:8px 10px;border-bottom:1px solid #E2E8F0;text-align:center;font-weight:700;color:{style["text"]};">{score_val}</td>'
                f'<td style="padding:8px 10px;border-bottom:1px solid #E2E8F0;color:#475569;font-size:12px;">{html.escape(reasons_text)}</td>'
                f"</tr>"
            )
        metros_section = (
            '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" '
            'style="border-collapse:collapse;font-size:13px;border:1px solid #E2E8F0;border-radius:6px;">'
            '<thead><tr style="background-color:#F1F5F9;color:#334155;text-align:left;">'
            '<th style="padding:8px 10px;border-bottom:1px solid #CBD5E1;">都市圈 / 区域</th>'
            '<th style="padding:8px 10px;border-bottom:1px solid #CBD5E1;text-align:center;">人口</th>'
            '<th style="padding:8px 10px;border-bottom:1px solid #CBD5E1;text-align:center;">风险分</th>'
            '<th style="padding:8px 10px;border-bottom:1px solid #CBD5E1;">主要触发因子</th>'
            "</tr></thead>"
            f"<tbody>{rows_html}</tbody></table>"
        )
    else:
        metros_section = (
            '<div style="padding:12px 14px;background-color:#F8FAFC;border:1px solid #E2E8F0;'
            'border-radius:6px;color:#475569;font-size:13px;">'
            "当前监测的 45 个美国核心都市圈均处于低风险状态，暂无高风险洪涝或热带风暴覆盖。"
            "</div>"
        )

    button_html = ""
    clean_url = (dashboard_url or "").strip()
    if clean_url:
        button_html = (
            '<div style="margin:20px 0 8px 0;text-align:center;">'
            f'<a href="{html.escape(clean_url, quote=True)}" target="_blank" '
            'style="display:inline-block;padding:12px 24px;background-color:#0F172A;color:#FFFFFF;'
            'text-decoration:none;border-radius:6px;font-weight:600;font-size:14px;">'
            "打开浏览器交互看板 →</a></div>"
        )

    title_text = str(project.get("project_title") or project.get("title") or "美国洪涝与飓风跨境电商广告决策监控")

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(title_text)}</title>
</head>
<body style="margin:0;padding:0;background-color:#F1F5F9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'PingFang SC','Microsoft YaHei',sans-serif;color:#1E293B;">
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#F1F5F9;padding:16px 8px;">
  <tr>
    <td align="center">
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:640px;background-color:#FFFFFF;border-radius:10px;overflow:hidden;border:1px solid #E2E8F0;">
        <tr>
          <td style="padding:20px;background-color:{style['bg']};color:#FFFFFF;">
            <div style="font-size:12px;opacity:0.9;letter-spacing:0.5px;">{html.escape(title_text)}</div>
            <div style="margin-top:6px;font-size:22px;font-weight:700;line-height:1.3;">
              [{html.escape(level)}] {html.escape(style['label_zh'])}
            </div>
            <div style="margin-top:10px;font-size:14px;">
              广告投放热度指数：<strong>{ad_index}/100</strong> &nbsp;|&nbsp;
              受影响都市圈：<strong>{affected_count}</strong> 个（约 <strong>{affected_pop}M</strong> 人口）
            </div>
            <div style="margin-top:6px;font-size:12px;opacity:0.92;">
              触发原因：{html.escape(reason_zh)} &nbsp;|&nbsp; 解读来源：{html.escape(_source_label(brief.get('source')))}
            </div>
          </td>
        </tr>
        {deescalated_banner}
        <tr>
          <td style="padding:20px;">
            <div style="padding:14px 16px;background-color:{style['soft_bg']};border:1px solid {style['border']};border-radius:8px;">
              <div style="font-size:12px;font-weight:700;color:{style['text']};margin-bottom:4px;">一句话决策结论</div>
              <div style="font-size:16px;font-weight:700;color:#0F172A;line-height:1.5;">{html.escape(headline)}</div>
            </div>

            <h3 style="margin:18px 0 8px 0;font-size:15px;color:#0F172A;">广告投放与备货操作建议</h3>
            <p style="margin:0;font-size:14px;line-height:1.65;color:#334155;">{html.escape(ad_action)}</p>

            <h3 style="margin:16px 0 8px 0;font-size:15px;color:#0F172A;">未来 1–7 天黄金窗口分析</h3>
            <p style="margin:0;font-size:14px;line-height:1.65;color:#334155;">{html.escape(window_analysis)}</p>

            <h3 style="margin:16px 0 8px 0;font-size:15px;color:#0F172A;">NOAA 官方信号要点</h3>
            <ul style="margin:0;padding-left:18px;font-size:13px;line-height:1.6;color:#334155;">
              {highlights_html}
            </ul>

            <h3 style="margin:18px 0 10px 0;font-size:15px;color:#0F172A;">Top 受影响美国都市圈</h3>
            {metros_section}

            <div style="margin-top:18px;padding:12px 14px;background-color:#FFF7ED;border:1px solid #FED7AA;border-radius:8px;">
              <div style="font-size:13px;font-weight:700;color:#9A3412;margin-bottom:4px;">合规稳价与履约风险提示 (Price Gouging Notice)</div>
              <div style="font-size:13px;line-height:1.6;color:#7C2D12;">{html.escape(risk_notes)}</div>
              <div style="margin-top:4px;font-size:12px;line-height:1.5;color:#9A3412;">
                建议在灾害应急窗口保持 Amazon / Walmart 历史稳定售价，勿异常大幅提价，避免触发平台公平定价审查或下架风险。
              </div>
            </div>

            {button_html}
          </td>
        </tr>
        <tr>
          <td style="padding:14px 20px;background-color:#F8FAFC;border-top:1px solid #E2E8F0;font-size:12px;color:#64748B;line-height:1.6;">
            <div>更新时间（北京时间）：{html.escape(generated_bjt)}</div>
            <div>更新时间（美东时间）：{html.escape(generated_et)} &nbsp;|&nbsp; UTC：{html.escape(generated_utc)}</div>
            <div style="margin-top:4px;">数据来源：NOAA / NWS / NHC / WPC / CPC 公开权威气象接口</div>
          </td>
        </tr>
      </table>
    </td>
  </tr>
</table>
</body>
</html>"""


def render_email_text(latest_doc: dict[str, Any], reason: str, dashboard_url: str = "") -> str:
    """Render plain-text version of the decision alert email."""
    signal = latest_doc.get("signal") or {}
    brief = latest_doc.get("brief") or latest_doc.get("ai_brief") or {}
    summary = latest_doc.get("summary") or {}

    level = str(signal.get("level") or "GREEN").upper()
    ad_index = int(signal.get("ad_index") or 0)
    reason_zh = REASON_LABELS_ZH.get(reason, reason)
    headline = str(brief.get("headline") or signal.get("headline") or "NOAA 气象广告监测简报")
    ad_action = str(brief.get("ad_action") or "")
    window_analysis = str(brief.get("window_analysis") or "")
    risk_notes = str(brief.get("risk_notes") or "")
    highlights = [str(item) for item in (brief.get("noaa_highlights") or []) if str(item).strip()]

    lines = [
        f"【{level}】美国洪涝与飓风电商广告决策监控 | 热度指数: {ad_index}/100",
        f"触发原因: {reason_zh} | 解读来源: {_source_label(brief.get('source'))}",
        f"受影响都市圈: {summary.get('affected_metros_count', 0)} 个 | 覆盖人口: {summary.get('affected_pop_millions', 0)}M",
        "",
    ]

    if reason == "deescalated":
        lines.extend(
            [
                "【风险解除回调提醒】气象威胁已降至安全水平，建议逐步回调防汛应急广告预算。",
                "",
            ]
        )

    lines.extend(
        [
            f"核心结论: {headline}",
            "",
            f"广告与备货建议: {ad_action}",
            f"未来1-7天窗口分析: {window_analysis}",
            "",
            "NOAA 信号要点:",
        ]
    )
    for item in highlights:
        lines.append(f"- {item}")

    top_metros = _get_top_metros_for_display(latest_doc, limit=8)
    lines.append("")
    lines.append("Top 受影响都市圈:")
    if top_metros:
        for metro in top_metros:
            name = metro.get("name_zh") or metro.get("name_en") or metro.get("id")
            state = metro.get("state") or "-"
            pop = float(metro.get("pop_millions") or 0)
            score = int(round(float(metro.get("score") or 0)))
            lines.append(f"- {name} ({state}) | 人口 {pop:.1f}M | 风险分 {score} | {_format_reasons(metro)}")
    else:
        lines.append("- 当前 45 个核心都市圈暂无显著风险。")

    lines.extend(
        [
            "",
            f"合规稳价提示: {risk_notes}",
            "请勿在灾害期间异常大幅涨价，防范 Amazon / Walmart Price Gouging 审核。",
            "",
            f"更新时间(BJT): {latest_doc.get('generated_at_bjt', '-')}",
            f"更新时间(ET): {latest_doc.get('generated_at_et', '-')}",
        ]
    )
    if (dashboard_url or "").strip():
        lines.append(f"交互看板链接: {dashboard_url.strip()}")

    return "\n".join(lines)


def _build_subject(latest_doc: dict[str, Any], reason: str) -> str:
    signal = latest_doc.get("signal") or {}
    brief = latest_doc.get("ai_brief") or {}
    level = str(signal.get("level") or "GREEN").upper()
    ad_index = int(signal.get("ad_index") or 0)
    headline = str(brief.get("headline") or signal.get("headline") or "气象监测简报")
    prefix = "【风险解除回调】" if reason == "deescalated" else f"【{level} · 指数{ad_index}】"
    return f"{prefix} {headline}"


def send_alert_email(
    latest_doc: dict[str, Any],
    reason: str,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Send decision alert email via SMTP SSL or STARTTLS without crashing on missing config."""
    source_env = os.environ if env is None else env
    cfg = resolve_smtp_config(source_env)

    if (
        not cfg["host"]
        or not cfg["port"]
        or not cfg["user"]
        or not cfg["password"]
        or not cfg["mail_to"]
    ):
        return {"sent": False, "error": "missing_smtp_config"}

    dashboard_url = (source_env.get("DASHBOARD_URL") or "").strip()
    subject = _build_subject(latest_doc, reason)
    text_body = render_email_text(latest_doc, reason, dashboard_url=dashboard_url)
    html_body = render_email_html(latest_doc, reason, dashboard_url=dashboard_url)

    msg = MIMEMultipart("alternative")
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = formataddr((str(Header("美国洪涝广告监控", "utf-8")), cfg["mail_from"]))
    msg["To"] = ", ".join(cfg["mail_to"])
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    try:
        if cfg["use_ssl"]:
            with smtplib.SMTP_SSL(cfg["host"], int(cfg["port"]), timeout=30) as server:
                server.login(cfg["user"], cfg["password"])
                server.sendmail(cfg["mail_from"], cfg["mail_to"], msg.as_string())
        else:
            with smtplib.SMTP(cfg["host"], int(cfg["port"]), timeout=30) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(cfg["user"], cfg["password"])
                server.sendmail(cfg["mail_from"], cfg["mail_to"], msg.as_string())

        return {
            "sent": True,
            "recipients": cfg["mail_to"],
            "reason": reason,
            "subject": subject,
        }
    except Exception as exc:
        return {
            "sent": False,
            "error": f"{type(exc).__name__}: {exc}",
            "recipients": cfg["mail_to"],
            "reason": reason,
        }
