<div align="center">

# 🌊 US Flood & Hurricane Ad Radar

**零服务器 NOAA 权威气象情报与美国站跨境电商广告决策监控看板**

**[English](README.md)** | **简体中文**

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
    <img src="https://img.shields.io/badge/%F0%9F%9A%80_Live_Dashboard-%E6%89%93%E5%BC%80%E5%AE%9E%E6%97%B6%E4%BA%A4%E4%BA%92%E7%9C%8B%E6%9D%BF-0F172A?style=for-the-badge" alt="Live Dashboard" />
  </a>
  &nbsp;
  <a href="https://github.com/czxiong112/us-flood-ad-radar/generate">
    <img src="https://img.shields.io/badge/%E2%9A%A1_Use_This_Template-3%E5%88%86%E9%92%9F%E5%85%8D%E8%B4%B9%E9%83%A8%E7%BD%B2-16A34A?style=for-the-badge" alt="Use This Template" />
  </a>
</p>

<br />

<img src="docs/assets/dashboard-preview.png" alt="美国洪涝与飓风跨境电商广告决策监控看板" width="92%" />

<br />

<details>
<summary><strong>📸 查看更多界面预览：380px 都市圈详情抽屉 &amp; 手机端自适应布局</strong></summary>
<br />
<table>
  <tr>
    <td align="center" width="64%">
      <strong>380px 都市圈详情抽屉</strong><br />
      <sub>四阶段时间窗风险进度条、HazSimp 大白话灾情翻译与一键复制投放州/都市圈</sub><br /><br />
      <img src="docs/assets/drawer-preview.png" alt="都市圈详情抽屉预览" width="96%" />
    </td>
    <td align="center" width="36%">
      <strong>手机端自适应布局</strong><br />
      <sub>随时随地 5 秒查红黄绿灯决策</sub><br /><br />
      <img src="docs/assets/mobile-preview.png" alt="移动端响应式看板预览" width="94%" />
    </td>
  </tr>
</table>
</details>

</div>

---

## 🎯 为什么做这个项目？（跨境实操痛点与合规护栏）

美国洪涝、暴雨与飓风季往往带来爆发性的应急搜索流量，但传统的“看到新闻再加预算”往往已经**滞后 2–4 天**——等 Amazon FBA 或 Walmart WFS 快递送到时，暴雨已经过去，白白烧掉高昂 CPC 甚至引发灾后退单。

本项目完全运行在免费云端，每天自动拉取 **NOAA 17 路一手官方数据源**，结合 **美国 45 个核心消费都市圈人口规模** 与 **店铺真实物流提前期（`delivery_lead_days`）**，输出贴合跨境实战的广告决策：

- **提前 2–5 天卡位黄金窗口（严格对齐 FBA/WFS 配送周期）**  
  精准区分 **Day 1（临灾/已发生，谨防快递赶不上空烧广告费）**、**Day 2–5（黄金放量窗，确保灾前送达）**、**Day 3–7（河洪与热带气旋中期窗）** 与 **Day 8–14（远期库存补货雷达）**。
- **诚实的跨平台广告分工（绝不给“Amazon SP 按州定向”这种伪建议）**
  - **Amazon SP / Walmart SP（无原生地域定向）**：聚焦 **提前 3–5 天全站防汛核心词阶梯加预算**、Top-of-Search 竞价拉升，以及受灾区域就近 FBA/WFS 仓可用库存与入仓拥堵核查。
  - **Google Ads / Meta Ads / Walmart Display / Amazon DSP（原生地域定向）**：直接从看板抽屉一键复制受灾州/都市圈定向名单；在 Google/Meta 智能出价（Smart Bidding）下直接调整 **Campaign 预算与 tCPA/tROAS 目标**（而非会被智能出价忽略的手动 Bid Modifiers）。
- **内置合规与履约安全红线**
  - **Price Gouging（灾期防哄抬物价）**：提醒美国多州应急期 **10%–20% 限涨红线**，并督促运营 **锁定 Repricer 自动调价上限**，防范 Amazon / Walmart 公平定价审核下架。
  - **FBM 假期模式防 LSR 考核**：针对红灯区域 FBM 自发货卖家，提前提示延长 Handling Time 或开启假期模式，防止末端物流瘫痪触发迟发率（LSR）警告。
- **零污染 Serverless 架构**
  - 依托 **GitHub Actions (`deploy-pages@v4`) + 独立孤儿 `data` 分支** 托管运行状态与历史趋势——**`main` 分支永远 0 条机器人提交记录！**
  - 矢量地图图层采用 **Douglas-Peucker 算法抽稀压缩**，前端 GeoJSON 体积从约 1.8 MB 骤降至 **~160 KB**，手机端秒开。

> **适用类目**：吸水膨胀防洪沙袋（Water Activated Flood Barriers）、防洪挡水板/门闸、家用/地下室抽水泵（Sump Pump）、重型防水篷布、便携储能电源/应急发电机、除湿机与应急照明净水装备。

---

## 🛰️ NOAA 官方数据源与打分引擎（17 路子源 × 45 城）

每次巡检并发拉取 **17 路 NOAA / NWS / NHC / WPC / CPC 官方公开接口**，内置源健康度监控（看板与邮件底部实时展示 `NOAA 官方源 17/17 正常` 徽章），并对 **美国 45 个核心都市圈** 按人口、历史洪涝系数与店铺 `custom_weight` 综合评分：

| NOAA 机构 | 官方产品与图层 | 子源数 | 预报窗口 | 电商实战用途 |
| :--- | :--- | :---: | :---: | :--- |
| **WPC** | 强降雨超量风险展望（ERO Day 1–5） | 5 | Day 1–5 | 捕捉内陆与沿海暴雨洪涝，驱动 Day 2–5 黄金加投窗 |
| **WPC** | 7 天累计降水量（QPF ≥ 2 英寸）& 重大河流洪水展望 | 2 | Day 1–7 | 量化未来一周真实雨量压力与流域洪峰风险 |
| **CPC** | 全美气象灾害展望（Day 3–7 & Day 8–14） | 2 | Day 3–14 | 超前雷达！竞品反应前提前核查 FBA/WFS 库存 |
| **NHC** | 活跃热带风暴 JSON、7 天生成区、路径锥与预报线、大西洋/东太 RSS | 5 | Day 1–7 | 紧盯墨西哥湾与东南沿海飓风动态 |
| **NWS** | 实时洪水与热带风暴 Watch / Warning 警报 | 1 | Day 0–2 | 识别「仅剩 0–24h 临灾尾声」，避免快递无法灾前送达时盲目烧钱 |
| **WPC** | 定量降水与延伸期预报员专业讨论原文 | 2 | Day 1–7 | 为可选 Gemini AI 商业解读提供权威气象逻辑依据 |

**三色信号灯**：`🟢 绿灯`（指数 0–29，常态静默）· `🟡 黄灯`（30–59，排查库存与早鸟词预热）· `🔴 红灯`（60–100，黄金窗口加速放量）。

---

## ⚡ 3 分钟零成本部署教程（Public 仓库完全免费）

> **0 个 Secret 即可上线你的专属实时交互看板！**  
> **只需填 1 个 Secret，立刻开启手机端/群机器人/邮件预警推送！**  
> *(GitHub 对 Public 公开仓库提供免费不限额的 Actions 时长与 Pages 托管；所有密钥均加密保存在 GitHub Secrets 中，绝不会暴露在公开代码里。)*

### 第 1 步：一键创建你的 Public 仓库
点击顶部绿色按钮 **[⚡ Use This Template](https://github.com/czxiong112/us-flood-ad-radar/generate)**（推荐卖家使用，仓库提交历史最清爽）或点击右上角 **Fork**，确保仓库可见性选择 **Public**。

### 第 2 步：开启 GitHub Pages（GitHub Actions 模式）
进入你的仓库 → **Settings（设置）** → 左侧 **Pages** → 在 **Build and deployment** 下将 **Source** 选择为 **`GitHub Actions`**（无需手动选分支或 `/docs` 目录，工作流会自动部署）。

### 第 3 步：（可选）填入 1 个通知 Secret 与免费 AI Key
进入 **Settings** → 左侧 **Secrets and variables** → **Actions** → 点击 **New repository secret**：

- **最省心方案（只需填 1 个 Secret，任选其一或叠加）**：
  - 企业微信群机器人：填 `NOTIFY_WECOM_WEBHOOK`（30 秒搞定，手机秒收）
  - 飞书群机器人：填 `NOTIFY_FEISHU_WEBHOOK`（支持最新 Schema 2.0 彩色卡片）
  - Resend 现代邮件 API：填 `NOTIFY_RESEND_API_KEY` + `MAIL_TO`（免折腾 SMTP 端口/授权码）
  - Discord / Slack / 钉钉 / Bark (iOS) / ntfy / Telegram：见下方渠道矩阵
- **推荐同时填写**：`DASHBOARD_URL` = `https://<你的GitHub用户名>.github.io/<你的仓库名>/`（卡片与邮件将自带一键直达看板按钮）。
- **可选免费 Gemini AI 解读**：填 `GEMINI_API_KEY`（默认使用 `gemini-4-hydrogen`，遇 HTTP 503 自动降级 `gemini-3.5-flash-lite`；不填或额度耗尽时自动无缝切换内置规则引擎，不影响运行）。

### 第 4 步：一键运行首次验收测试
1. 点击仓库顶部 **Actions** 标签页（如提示未启用工作流，点击绿色按钮启用）。
2. 在左侧点击 **US Flood & Hurricane Radar Monitor** → 点击右侧 **Run workflow**。
3. 将 **`force_notify`** 勾选为 **`true`**，点击绿色 **Run workflow** 按钮。
4. 等待 1–2 分钟变绿 ✅：你的 GitHub Pages 实时看板自动上线，配置的推送渠道也会立刻收到测试预警！

> ℹ️ **关于 GitHub 60 天定时任务休眠机制**：GitHub 规定 Public 仓库连续 60 天无代码提交时会自动暂停 cron 定时任务。由于本项目采用孤儿 `data` 分支保持 `main` 零污染，系统已内置 **第 50 天 Keepalive 提醒**（会在 Actions 日志打印提醒），届时只需在网页端微调一下配置或在 Actions 页点一下重新启用即可。

---

## 🔔 11 大零依赖通知渠道矩阵

全部 11 个渠道均**零新增第三方依赖**（仅复用 `requests` 与 Python 标准库），支持 **单渠道异常隔离**（某一个渠道报错绝不影响其他渠道送达）及 **UTF-8 字节级精准截断**（无论中文多长都不会截断底部看板链接）：

| 推送渠道 | 需配置的 Secret | 核心特性 |
| :--- | :--- | :--- |
| **企业微信群机器人** | `NOTIFY_WECOM_WEBHOOK` | 彩色 Markdown 高亮（`warning`/`info`/`comment`），严格 ≤ 3800 字节防拒收 |
| **飞书 / Lark 机器人** | `NOTIFY_FEISHU_WEBHOOK` | 交互卡片 **Schema 2.0**（红/橙/绿标题栏 + 一键跳转看板按钮） |
| **Discord** | `NOTIFY_DISCORD_WEBHOOK` | 彩色 Rich Embed 卡片（含指数/Diff/都市圈/建议）+ 429 自动退避 |
| **Resend 邮件 API** | `NOTIFY_RESEND_API_KEY` + `NOTIFY_RESEND_TO`（或 `MAIL_TO`） | 免 SMTP 端口配置，发送完整跨客户端 HTML + 纯文本决策邮件 |
| **Telegram Bot** | `NOTIFY_TELEGRAM_TOKEN` + `NOTIFY_TELEGRAM_CHAT_ID` | HTML 安全转义（≤ 3900 字）+ 底部 Inline URL 跳转按钮 |
| **钉钉群机器人** | `NOTIFY_DINGTALK_WEBHOOK`（可选 `NOTIFY_DINGTALK_SECRET`） | ActionCard 卡片按钮 + 可选 HMAC-SHA256 安全加签 |
| **Bark (iOS)** | `NOTIFY_BARK_URL` | 红/黄灯自动触发 iOS `timeSensitive` 时效性强提醒（≤ 3500 字节） |
| **ntfy** | `NOTIFY_NTFY_URL` | Markdown 推送、RFC 2047 中文安全标题、优先级 `5`/`4`/`3` + 429 重试 |
| **Slack** | `NOTIFY_SLACK_WEBHOOK` | Block Kit 富文本卡片 + Primary 跳转按钮 |
| **通用 Webhook** | `NOTIFY_WEBHOOK_URL` | 推送标准结构化 JSON，轻松接入 Zapier / Make / n8n / 自建 ERP |
| **传统 SMTP 邮箱** | `SMTP_PROVIDER`, `SMTP_USER`, `SMTP_PASS`, `MAIL_TO` | 内置 QQ / 163 / Gmail / Outlook 预设 + 自定义 SSL/STARTTLS |

### 策略 A 零噪音防抖 & 「5 秒决策 + 4 象限 Diff」邮件
- **不轰炸收件箱**：日常绿灯保持静默，仅在 **信号升级**（绿→黄→红）、**新增 300 万+ 人口大城入警**、**持续预警满 24 小时刷新**、**风险解除退回绿灯（提醒回调预算）** 或手动 `force_notify` 时触发推送。
- **5 秒决策邮件设计**：45 字移动端锁屏标题（无双括号）、隐藏 Preheader 摘要、首屏 5 秒决策卡 + 46px 跨客户端 Bulletproof VML 按钮、**4 象限 Diff 对比（🆕 新入雷达 / 🔺 风险升级 / ⬇️ 已降温可回调预算 / 📊 状态摘要）**、移动端 2 行都市圈卡片，全篇严格 Table 布局（`< 80 KB`，零 `flex`/`grid`/`float`，完美兼容 QQ 邮箱 / Outlook / Apple Mail / Gmail）。

---

## 📖 新手卖家保姆级配置指南（1-Secret 群机器人 / 传统 SMTP 授权码 / 免费 Gemini Key）

<details>
<summary><strong>1️⃣ 30 秒接入企业微信 / 飞书 / Resend（推荐，无需折腾 SMTP）</strong></summary>

- **企业微信（`NOTIFY_WECOM_WEBHOOK`）**：打开运营内部群 → 右上角群设置 → **群机器人** → 添加机器人 → 复制 Webhook 地址（形如 `https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=...`）填入 GitHub Secret。
- **飞书（`NOTIFY_FEISHU_WEBHOOK`）**：打开飞书群 → 群设置 → **群机器人** → 添加自定义机器人 → 复制 Webhook 地址填入 GitHub Secret。
- **Resend 邮件（`NOTIFY_RESEND_API_KEY`）**：免费注册 [Resend](https://resend.com/) → 创建 API Key 填入 `NOTIFY_RESEND_API_KEY`，并在 `MAIL_TO` 填入你的收件邮箱即可发信（默认发件人为 `US Flood Radar <onboarding@resend.dev>`）。

</details>

<details>
<summary><strong>2️⃣ 四大常用邮箱开启 SMTP 与获取授权码步骤（QQ / 163 / Gmail / Outlook）</strong></summary>

系统内置了四大常用邮箱的官方连接参数（配置 `SMTP_PROVIDER` 后无需手填 Host 与端口）：

| `SMTP_PROVIDER` 值 | SMTP 服务器 (`host`) | 端口 (`port`) | 加密方式 | `SMTP_PASS` 密码类型 |
| :--- | :--- | :---: | :---: | :--- |
| `qq` | `smtp.qq.com` | `465` | SSL | **QQ 邮箱 16 位授权码** |
| `163` | `smtp.163.com` | `465` | SSL | **163 邮箱客户端授权密码** |
| `gmail` | `smtp.gmail.com` | `587` | STARTTLS | **Google 应用专用密码 (App Password)** |
| `outlook` | `smtp.office365.com` | `587` | STARTTLS | **微软应用密码 / 账号密码** |

> ⚠️ **注意**：`SMTP_PASS` 填写的是 **SMTP 授权码 / 应用专用密码**，**不是**邮箱网页登录密码！同时需填写 `SMTP_USER`（发信邮箱）和 `MAIL_TO`（收件邮箱，多人用英文逗号分隔）。

1. **QQ 邮箱获取授权码**：电脑登录 [QQ 邮箱网页版](https://mail.qq.com/) → 顶部 **设置** → **账号（账户与安全）** → 下滑找到 **POP3/IMAP/SMTP服务** → 开启 **POP3/SMTP服务** → 按提示短信验证后，复制弹出的 **16 位英文授权码** 填入 `SMTP_PASS`。
2. **163 网易邮箱获取授权码**：登录 [163 邮箱网页版](https://mail.163.com/) → 顶部 **设置** → **POP3/SMTP/IMAP** → 勾选开启 **IMAP/SMTP服务** → 点击 **新增授权密码** → 验证后复制一次性授权码填入 `SMTP_PASS`。
3. **Gmail 获取应用专用密码**：登录 [Google 账号安全中心](https://myaccount.google.com/security) → 先开启 **两步验证（2-Step Verification）** → 访问 [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) → 输入名称 `US Flood Radar` 创建 → 复制生成的 **16 位密码（去掉空格）** 填入 `SMTP_PASS`。
4. **Outlook / Hotmail 注意事项**：如开启两步验证，请前往 [Microsoft 账号安全设置](https://account.live.com/proofs/manage/additional) 创建 **应用密码**；若个人 Outlook 账号在云端 IP 被拦截，建议改用 **QQ / 163 / Gmail / Resend** 发信，把 Outlook 放在 `MAIL_TO` 收信。

</details>

<details>
<summary><strong>3️⃣ 获取免费 Google AI Studio Gemini API Key（可选）</strong></summary>

1. 使用 Google 账号访问 [Google AI Studio](https://aistudio.google.com/)。
2. 点击左侧 **Get API key** → **Create API key**。
3. 将生成的 Key 填入 GitHub Secret `GEMINI_API_KEY`（免费层即可满足每天 2 次巡检；不填也完全不影响规则引擎正常运行）。

</details>

---

## 🛠️ 店铺个性化定制与本地开发

### 网页端直接改 JSON（零代码适配你的店铺）
- **`src/config/profile.json`**：修改 `delivery_lead_days`（FBA/WFS 填 `2`，FBM/独立站普邮建议改为 `3` 或 `4` 并同步调整 `golden_window_days` 为 `[3, 7]`）、在售防汛 SKU 名称及预算话术。
- **`src/config/metros.json`**：根据店铺真实历史出单州分布，调整 45 个美国都市圈的 `custom_weight`（如重点出单城市调高至 `1.3–1.5`，缺货区域调低至 `0.5–0.7`）。

### 本地运行与调试
```bash
git clone https://github.com/czxiong112/us-flood-ad-radar.git
cd us-flood-ad-radar
pip install -r requirements.txt
cp .env.example .env

# 运行全部单元测试
python -m pytest -v

# 拉取真实 NOAA 数据并本地预览重构后的 HTML 邮件（不触发真实发信）
python -m src.main --dry-run-email --force-notify --preview-path email_preview.html
```

---

## 🤝 参与贡献、安全声明与开源协议

- **参与贡献**：欢迎提交 PR、补充新通知渠道插件或优化都市圈权重，详见 [CONTRIBUTING.md](CONTRIBUTING.md)。
- **安全规范**：严禁提交 `.env` 文件或在 Public Actions 日志中打印任何密钥，漏洞反馈请参见 [SECURITY.md](SECURITY.md)。
- **免责声明**：本项目所有气象数据均实时抓取自美国 NOAA 公开接口，仅用于跨境电商广告与备货排期辅助，**不构成任何生命财产安全预警、应急疏散指令或投资承诺**。
- **开源协议**：基于 [MIT License](LICENSE) 开源发布，欢迎 Star、Use This Template 并结合自身类目二次定制。
