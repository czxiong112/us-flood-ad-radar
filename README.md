<div align="center">

# 🌊 US Flood & Hurricane Ad Radar

**Zero-Server NOAA Weather Intelligence & E-Commerce Ad Decision Dashboard**

**English** | **[简体中文](README.zh-CN.md)**

<p>
  <a href="https://github.com/czxiong112/us-flood-ad-radar/actions/workflows/monitor.yml">
    <img src="https://github.com/czxiong112/us-flood-ad-radar/actions/workflows/monitor.yml/badge.svg" alt="Monitor Pipeline" />
  </a>
  <a href="https://github.com/czxiong112/us-flood-ad-radar/actions/workflows/ci.yml">
    <img src="https://github.com/czxiong112/us-flood-ad-radar/actions/workflows/ci.yml/badge.svg" alt="CI Tests" />
  </a>
  <a href="https://github.com/czxiong112/us-flood-ad-radar/stargazers">
    <img src="https://img.shields.io/github/stars/czxiong112/us-flood-ad-radar?style=social" alt="GitHub Stars" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" />
  </a>
  <a href="https://www.python.org/downloads/">
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python 3.11+" />
  </a>
</p>

<p>
  <a href="https://czxiong112.github.io/us-flood-ad-radar/">
    <img src="https://img.shields.io/badge/%F0%9F%9A%80_Live_Dashboard-Open_Interactive_Map-0F172A?style=for-the-badge" alt="Live Dashboard" />
  </a>
  &nbsp;
  <a href="https://github.com/czxiong112/us-flood-ad-radar/generate">
    <img src="https://img.shields.io/badge/%E2%9A%A1_Use_This_Template-Deploy_in_3_Mins-16A34A?style=for-the-badge" alt="Use This Template" />
  </a>
</p>

<br />

<img src="docs/assets/dashboard-preview.png" alt="US Flood & Hurricane Ad Radar Interactive Dashboard" width="92%" />

<br />

<details>
<summary><strong>📸 More Screenshots: 380px Metro Detail Drawer &amp; Mobile Responsive View</strong></summary>
<br />
<table>
  <tr>
    <td align="center" width="64%">
      <strong>380px Metro Detail Drawer</strong><br />
      <sub>4-stage lead-time risk bars, HazSimp plain-language signals &amp; 1-click ad-targeting copy</sub><br /><br />
      <img src="docs/assets/drawer-preview.png" alt="Metro Detail Drawer with 4-stage risk bars and HazSimp signals" width="96%" />
    </td>
    <td align="center" width="36%">
      <strong>Mobile Responsive View</strong><br />
      <sub>On-the-go decision cards for sellers</sub><br /><br />
      <img src="docs/assets/mobile-preview.png" alt="Mobile Responsive Dashboard View" width="94%" />
    </td>
  </tr>
</table>
</details>

</div>

---

## 🎯 Why This Project? (Commercial Reality & Guardrails)

Waiting for flood or hurricane headlines on the news means your ads are already **2–4 days late**—by the time Prime or WFS delivers a water-activated flood barrier or sump pump, the storm has already passed and your high-CPC clicks are wasted.

**US Flood & Hurricane Ad Radar** ingests **17 live NOAA official feeds** twice daily on GitHub Actions, scores **45 major US consumer metros** against your actual shipping lead time (`delivery_lead_days`), and turns raw meteorology into an honest, platform-aware e-commerce playbook:

- **Lead Storms by 2–5 Days (FBA/WFS Lead-Time Aligned)**  
  Separates **Day 1 (Imminent/Occurring — avoid late ad burn)**, **Day 2–5 (Golden Scaling Window — orders arrive before landfall)**, **Day 3–7 (River Flood & Tropical Mid-Range)**, and **Day 8–14 (Early Inventory Radar)** so your ad spend matches real delivery windows.
- **Honest Cross-Platform Ad Routing (No Fake "Geo-Target Amazon SP" Advice)**
  - **Amazon SP / Walmart SP (No Native Geo-Targeting)**: Trigger **3–5 days early** using national core emergency-keyword budget ramps, Top-of-Search bid boosts, and regional FBA/WFS inventory & FC closure checks.
  - **Google Ads / Meta Ads / Walmart Display / Amazon DSP (Native Geo-Targeting)**: Use 1-click state & metro targeting lists from the dashboard drawer; adjust **Smart Bidding campaign budgets & tCPA/tROAS targets** (instead of manual Bid Modifiers that Smart Bidding ignores).
- **Built-In Compliance & Fulfillment Guardrails**
  - **Price Gouging Protection**: Reminds operators of **10%–20% state emergency price-increase caps** and **Repricer ceiling locks** to avoid Amazon/Walmart Fair Pricing Policy takedowns.
  - **FBM LSR Protection**: Alerts FBM sellers in red-zone metros to extend Handling Time or enable **Vacation Mode** before carrier disruptions damage Late Shipment Rate (LSR).
- **Zero-Pollution Serverless Architecture**
  - Runs 100% free on **GitHub Actions** (`deploy-pages@v4`) with an **orphan `data` branch** for rolling state & history — **`main` stays clean with 0 bot commits!**
  - **Douglas-Peucker simplified GeoJSON** shrinks web map payloads from ~1.8 MB down to **~160 KB** for instant mobile loading.

> **Target Categories**: Water-activated flood barriers & sandbags, flood gates/panels, sump & utility pumps, heavy-duty tarps, portable power stations & generators, dehumidifiers, and emergency lighting/water filtration.

---

## 🛰️ NOAA Official Data Sources & Scoring Engine

Every run polls **17 official NOAA / NWS / NHC / WPC / CPC sub-feeds** with per-source health tracking (`17/17 OK` badge in both dashboard and emails) and evaluates **45 US consumer metros** weighted by population, flood propensity, and your store's `custom_weight`:

| NOAA Agency | Official Feed / Layer | Sub-Feeds | Forecast Window | Commercial Purpose |
| :--- | :--- | :---: | :---: | :--- |
| **WPC** | Excessive Rainfall Outlook (ERO Day 1–5) | 5 | Day 1–5 | Core inland & coastal heavy-rain flood risk; powers the Day 2–5 golden scaling window |
| **WPC** | 7-Day Quantitative Precipitation (QPF ≥ 2 in) & Significant River Flood Outlook | 2 | Day 1–7 | Quantifies multi-day rainfall accumulation and major basin flood crests |
| **CPC** | US Hazards Outlook (Day 3–7 & Day 8–14) | 2 | Day 3–14 | Early radar for inventory checks & pre-storm keyword warm-up |
| **NHC** | Active Storms JSON, 7-Day Tropical Development Area, Cones & Tracks, Atlantic/East Pacific RSS | 5 | Day 1–7 | Tracks Gulf Coast & Atlantic hurricanes before landfall surges |
| **NWS** | Active Flood & Tropical Watch / Warning Alerts | 1 | Day 0–2 | Detects imminent/occurring tail-only events so you don't waste budget when shipping can't arrive in time |
| **WPC** | Quantitative Precipitation & Extended Forecast Discussions | 2 | Day 1–7 | Feeds expert forecaster context into the optional Gemini AI brief |

**Signal Levels**: `🟢 GREEN` (Ad Index 0–29, quiet) · `🟡 YELLOW` (30–59, inventory & early warm-up) · `🔴 RED` (60–100, golden scaling window).

---

## ⚡ 3-Minute Zero-Cost Deployment

> **0 Secrets** required to launch your own live GitHub Pages dashboard.  
> Add **just 1 Secret** to unlock instant mobile push, group-chat cards, or email alerts.

### Step 1 — Create Your Public Repo
Click **[⚡ Use This Template](https://github.com/czxiong112/us-flood-ad-radar/generate)** (recommended for sellers so your repo history starts clean) or **Fork** this repository as a **Public** repo (free unlimited GitHub Actions minutes + free GitHub Pages).

### Step 2 — Enable GitHub Pages via GitHub Actions
Go to **Settings → Pages → Build and deployment → Source** and select **`GitHub Actions`** (no branch/folder setup needed; `deploy-pages@v4` publishes `docs/` automatically).

### Step 3 — (Optional) Add 1 Notification Secret & Optional Gemini AI Key
Go to **Settings → Secrets and variables → Actions → New repository secret**:
- **Quick 1-Secret Alerts (Pick any one or combine multiple)**: e.g., `NOTIFY_WECOM_WEBHOOK`, `NOTIFY_FEISHU_WEBHOOK`, `NOTIFY_DISCORD_WEBHOOK`, `NOTIFY_RESEND_API_KEY` (+ `MAIL_TO`), `NOTIFY_SLACK_WEBHOOK`, `NOTIFY_BARK_URL`, or `NOTIFY_NTFY_URL`.
- **Or Traditional SMTP**: `SMTP_PROVIDER` (`qq` / `163` / `gmail` / `outlook`), `SMTP_USER`, `SMTP_PASS`, `MAIL_TO`.
- **Recommended**: `DASHBOARD_URL` = `https://<your-username>.github.io/<your-repo-name>/` (adds the 1-click dashboard button inside every alert).
- **Optional Free AI Brief**: `GEMINI_API_KEY` from [Google AI Studio](https://aistudio.google.com/) (defaults to `gemini-4-hydrogen` with automatic `gemini-3.5-flash-lite` fallback on HTTP 503 and a deterministic rule-engine fallback when unset or rate-limited).

### Step 4 — Run Your First Live Verification
1. Open the **Actions** tab → enable workflows if prompted → select **US Flood & Hurricane Radar Monitor**.
2. Click **Run workflow** → set **`force_notify` = `true`** → click **Run workflow**.
3. Within ~1–2 minutes, your live map deploys to GitHub Pages and your configured channel(s) receive a test decision card!

> ℹ️ **60-Day Scheduled Workflow Note**: GitHub automatically pauses cron workflows after 60 days of repository inactivity. Because our orphan `data` branch keeps `main` commit-free, the pipeline automatically emits a **50-day keepalive notice** in Actions logs reminding you to push a tiny tweak or click *Re-enable* once every two months.

---

## 🔔 Zero-Dependency Notification Channels Matrix

All **11 built-in channels** reuse only `requests` + Python stdlib (`smtplib`/`hmac`) with **per-channel fault isolation** (one failing channel never blocks others) and **UTF-8 byte-accurate truncation** that always preserves your dashboard link:

| Channel | Required Secret(s) | Highlights |
| :--- | :--- | :--- |
| **WeCom (企业微信)** | `NOTIFY_WECOM_WEBHOOK` | Color-coded Markdown (`warning`/`info`/`comment`), strict ≤ 3,800 UTF-8 bytes |
| **Feishu / Lark (飞书)** | `NOTIFY_FEISHU_WEBHOOK` | Interactive Card **Schema 2.0** (`red`/`orange`/`green` header) + action button |
| **Discord** | `NOTIFY_DISCORD_WEBHOOK` | Rich Embed card with Diff/Metro/Action fields & HTTP 429 `Retry-After` backoff |
| **Resend Email** | `NOTIFY_RESEND_API_KEY` + `NOTIFY_RESEND_TO` (or `MAIL_TO`) | 1-secret HTTPS email API sending the full cross-client HTML + text email |
| **Telegram** | `NOTIFY_TELEGRAM_TOKEN` + `NOTIFY_TELEGRAM_CHAT_ID` | HTML-escaped message (≤ 3,900 chars) + inline keyboard URL button |
| **DingTalk (钉钉)** | `NOTIFY_DINGTALK_WEBHOOK` (+ optional `NOTIFY_DINGTALK_SECRET`) | ActionCard with button + optional HMAC-SHA256 signature |
| **Bark (iOS)** | `NOTIFY_BARK_URL` | iOS `timeSensitive` push alerts for RED/YELLOW (≤ 3,500 UTF-8 bytes) |
| **ntfy** | `NOTIFY_NTFY_URL` | Markdown push with RFC 2047 ASCII-safe `Title`, priority `5`/`4`/`3` & 429 retry |
| **Slack** | `NOTIFY_SLACK_WEBHOOK` | Block Kit `header` + `mrkdwn` section + primary CTA button |
| **Generic Webhook** | `NOTIFY_WEBHOOK_URL` | Structured JSON `AlertPayload` for Zapier / Make / n8n / custom backends |
| **SMTP Email** | `SMTP_PROVIDER`, `SMTP_USER`, `SMTP_PASS`, `MAIL_TO` | Built-in presets for QQ, 163, Gmail, Outlook + custom SSL/STARTTLS |

### Strategy A Zero-Noise Debouncing & 5-Second Decision Email
- **Zero Inbox Fatigue**: Stays silent on steady `GREEN`. Alerts fire only on **level escalation** (`GREEN→YELLOW→RED`), **new ≥ 3M-pop major metro entry**, **24-hour sustained cooldown refresh**, **risk de-escalation** (`→GREEN` budget rollback notice), or manual `force_notify`.
- **5-Second Decision + 4-Quadrant Diff Email**: Mobile 45-char lock-screen subject (zero double brackets), hidden Preheader, above-the-fold KPI card + Outlook VML bulletproof CTA (`46px`), **4-Quadrant Diff** (`🆕 Newly Entered` / `🔺 Escalated` / `⬇️ Cooled Down — Scale Back Budget` / `📊 Status`), 2-row mobile metro cards, and strict cross-client HTML (`< 80 KB`, zero `flex`/`grid`/`float`).

---

## 🛠️ Customization & Local Development

### Tailor to Your Store (No Coding Needed)
- **`src/config/profile.json`**: Customize `delivery_lead_days` (`2` for FBA/WFS, `3–4` for FBM/DTC), `golden_window_days`, `platforms`, `product_examples`, and `budget_hints`.
- **`src/config/metros.json`**: Tune `custom_weight` (`0.5`–`1.5`) across all 45 US metros to match your store's historical order concentration or regional warehouse stock.

### Run Locally
```bash
git clone https://github.com/czxiong112/us-flood-ad-radar.git
cd us-flood-ad-radar
pip install -r requirements.txt
cp .env.example .env

# Run full pytest test suite
python -m pytest -v

# Execute live NOAA pipeline & preview rendered HTML email without sending
python -m src.main --dry-run-email --force-notify --preview-path email_preview.html
```

---

## 🤝 Contributing, Security & License

- **Contributing**: PRs, new notification plugins, and regional metro improvements are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
- **Security**: Never commit `.env` or echo Secrets in Public Actions logs. Report vulnerabilities responsibly via [SECURITY.md](SECURITY.md).
- **Disclaimer**: Weather data is fetched from public NOAA feeds for e-commerce ad planning only and does **not** constitute official life-safety or evacuation advice.
- **License**: Released under the [MIT License](LICENSE).
