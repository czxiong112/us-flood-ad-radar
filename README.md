# 🌊 美国洪涝与飓风跨境电商广告决策监控系统

> **基于 NOAA 一手官方气象数据，专为美国站防汛、应急与户外刚需类目卖家打造的「零成本云端监控 + 浏览器交互看板 + 零噪音邮件预警」开源决策工具。**

---

## 一、项目简介：谁适合使用本系统？

美国洪涝、暴雨、河流泛滥与大西洋/东太平洋飓风季节往往带来爆发性的应急搜索需求。传统的“看到新闻再加广告预算”通常已经滞后 **2–4 天**，等 FBA / WFS / 海外仓快递送达时灾害已经结束，白白浪费高昂 CPC。

本系统通过**免费自动运行在 GitHub Actions 云端**，直接抓取美国国家海洋和大气管理局（NOAA）的官方矢量预报与讨论文本，结合**美国 45 个核心消费都市圈人口规模**与**你的物流配送提前期（`delivery_lead_days`）**，每天为你输出清晰的三色广告信号灯（🟢 绿灯 / 🟡 黄灯 / 🔴 红灯）与 1–14 天下单窗口研判。

### 适用类目示例
- **防洪阻水类**：吸水膨胀防洪沙袋（Water Activated Flood Barriers）、防洪挡水板 / 门闸、防水胶带与密封条
- **排涝抽水类**：家用/地下室抽水泵（Sump Pump / Utility Pump）、排水软管
- **应急保障类**：防水篷布（Heavy Duty Tarps）、便携储能电源 / 应急发电机、应急照明与净水过滤装备

### 适用平台与广告渠道
- **电商平台**：Amazon US（FBA / FBM）、Walmart（WFS）、Shopify / 品牌独立站
- **投放渠道**：Amazon Sponsored Products / Brands、Walmart Connect、Google Ads、Meta Ads

---

## 二、核心亮点

1. **NOAA 6 大类一手官方源直连（7 路实时采集）**
   - **WPC 1–5 天强降雨风险（ERO）**：精准捕捉短中期内陆与沿海暴雨洪涝。
   - **WPC 7 天累计降水量预报（QPF ≥ 2 英寸）**：量化各都市圈未来一周真实雨量压力。
   - **WPC 重大河流洪水展望**：提前锁定密西西比河、俄亥俄河等流域持续性洪峰。
   - **CPC 3–7 天 & 8–14 天气象灾害展望**：超前雷达！在竞品还没反应过来前提前排查库存。
   - **NHC 国家飓风中心（实时风暴路径锥 + 7 天热带气旋生成区）**：盯紧墨西哥湾与东南沿海飓风动态。
   - **NWS 实时洪水 Watch / Warning**：用于识别「仅剩 0–24 小时临灾尾声」，防止盲目加投导致快递无法灾前送达。
2. **1–14 天黄金窗口期智能打分**
   - 结合 `delivery_lead_days`（默认 2 天）区分 **临灾尾声（0–24h）**、**黄金加投窗（第 2–5 天）**、**中期备战窗（第 6–7 天）** 与 **超前雷达（第 8–14 天）**，避免无效烧钱。
3. **策略 A 零噪音邮件机制**
   - 日常绿灯保持静默，仅在 **信号升级（绿→黄、黄→红、绿→红）** 或 **红灯持续超过 24 小时冷却期** 时发信，不轰炸收件箱；同时支持手动一键触发测试邮件。
4. **完全免费云端运行 + 电脑端交互看板**
   - 依托 **GitHub Actions + GitHub Pages** 免费托管，无需自己购买服务器、无需本地电脑 24 小时开机，即可随时在浏览器打开实时交互地图与都市圈明细表。

---

## 三、5 分钟免费上线部署教程（Public 仓库）

> 💡 **为什么建议设为 Public（公开）仓库？**  
> GitHub 对 **Public 仓库** 提供免费、无限额度的 GitHub Actions 运行时长和免费的 GitHub Pages 静态看板托管，完全零费用。所有邮箱账号、授权码和 API Key 都会存放在加密的 **GitHub Secrets** 中，不会泄露在代码里。

### 第 1 步：Fork 或上传代码到你的 GitHub Public 仓库

1. 登录 [GitHub](https://github.com/)。
2. 点击本仓库页面右上角的 **Fork** 按钮（或新建一个 **Public** 仓库并将本项目代码上传）。
3. 确保仓库可见性为 **Public**。

---

### 第 2 步：开启 GitHub Pages 浏览器看板

1. 进入你自己的仓库页面，点击顶部菜单栏的 **Settings（设置）**。
2. 在左侧导航栏点击 **Pages**。
3. 在 **Build and deployment** 下：
   - **Source** 选择 **Deploy from a branch**。
   - **Branch** 选择 **`main`**，文件夹选择 **`/docs`**，然后点击 **Save**。
4. 记下你未来的看板访问网址（格式通常为 `https://你的GitHub用户名.github.io/你的仓库名/`），稍后配置 Secrets 时会用到。

---

### 第 3 步：配置 GitHub Secrets（邮箱与可选 AI 参数）

在仓库页面点击 **Settings** → 左侧 **Secrets and variables** → **Actions** → 点击绿色按钮 **New repository secret**，逐项添加以下变量：

| Secret 名称 | 是否必填 | 说明与填写示例 |
| :--- | :---: | :--- |
| `SMTP_PROVIDER` | 必填（四选一） | 发信邮箱预设，填 **`qq`**、**`163`**、**`gmail`** 或 **`outlook`**（填了预设通常无需填写 `SMTP_HOST` 和 `SMTP_PORT`） |
| `SMTP_USER` | 必填 | 你的发信邮箱完整地址，例如 `123456@qq.com` 或 `name@gmail.com` |
| `SMTP_PASS` | 必填 | 邮箱的 **SMTP 授权码 / 应用专用密码**（⚠️ 注意：**不是**邮箱网页登录密码！获取方法见第 4 步） |
| `MAIL_TO` | 必填 | 接收预警通知的邮箱地址；若发给多位运营同事，可用英文逗号分隔，例如 `boss@qq.com,ads@163.com` |
| `DASHBOARD_URL` | 推荐填写 | 第 2 步记下的 GitHub Pages 地址，例如 `https://yourname.github.io/us-flood-monitor/`，会显示在邮件的“打开浏览器看板”按钮中 |
| `MAIL_FROM` | 可选 | 发件人显示邮箱，留空默认与 `SMTP_USER` 相同 |
| `SMTP_HOST` | 仅自定义邮箱填 | 使用企业邮箱或非四大预设邮箱时填写（同时把 `SMTP_PROVIDER` 留空） |
| `SMTP_PORT` | 仅自定义邮箱填 | 对应自定义邮箱的 SMTP 端口（如 `465` 或 `587`） |
| `GEMINI_API_KEY` | 可选 | Google AI Studio 免费 API Key，用于生成中文 AI 商业解读（不填系统会自动使用规则引擎兜底，不影响任何核心功能） |
| `GEMINI_MODEL` | 可选 | 默认使用 `gemini-4-hydrogen`；如需超轻量备选模型可填 `gemini-3.5-flash-lite` |

---

### 第 4 步：四大常用邮箱开启 SMTP 与获取授权码教程

系统内置了四大常用邮箱的官方连接参数（定义在 `src/config/settings.py`）：

| `SMTP_PROVIDER` 值 | SMTP 服务器 (`host`) | 端口 (`port`) | 加密方式 | 密码类型 |
| :--- | :--- | :---: | :---: | :--- |
| `qq` | `smtp.qq.com` | `465` | SSL | **QQ 邮箱授权码** |
| `163` | `smtp.163.com` | `465` | SSL | **163 邮箱客户端授权密码** |
| `gmail` | `smtp.gmail.com` | `587` | STARTTLS | **Google 应用专用密码 (App Password)** |
| `outlook` | `smtp.office365.com` | `587` | STARTTLS | **微软应用密码 / 账号密码**（视两步验证状态） |

#### 1. QQ 邮箱获取授权码步骤
1. 电脑浏览器登录 [QQ 邮箱网页版](https://mail.qq.com/)。
2. 点击顶部 **设置** → **账号**（或 **账户与安全**）。
3. 向下滚动找到 **POP3/IMAP/SMTP/Exchange/CardDAV/CalDAV服务**。
4. 开启 **POP3/SMTP服务**（或 **IMAP/SMTP服务**），按提示用微信或绑定手机号发送验证短信。
5. 验证通过后，屏幕会弹出一段 **16 位英文授权码**，复制保存并填入 GitHub Secret `SMTP_PASS`。

#### 2. 163 网易邮箱获取授权码步骤
1. 登录 [163 邮箱网页版](https://mail.163.com/)。
2. 点击顶部 **设置** → **POP3/SMTP/IMAP**。
3. 勾选开启 **IMAP/SMTP服务** 或 **POP3/SMTP服务**。
4. 点击 **新增授权密码**，完成手机扫码或短信验证后，系统会显示一次性授权码（仅展示一次），复制填入 `SMTP_PASS`。

#### 3. Gmail 获取应用专用密码步骤
1. 登录 [Google 账号安全中心](https://myaccount.google.com/security)。
2. 确保已开启 **两步验证（2-Step Verification）**（未开启无法生成应用密码）。
3. 在搜索框搜索 **应用专用密码（App passwords）**（或访问 [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords)）。
4. 应用名称输入 `US Flood Monitor`，点击创建，复制生成的 **16 位密码（去掉中间空格）** 填入 `SMTP_PASS`。

#### 4. Outlook / Hotmail 注意事项
1. 如微软账号开启了“两步验证”，需前往 [Microsoft 账号安全设置](https://account.live.com/proofs/manage/additional) 创建一个 **应用密码** 填入 `SMTP_PASS`。
2. 如部分个人 Outlook 账号在云端 IP 登录时被微软安全策略拦截，建议优先改用 **QQ 邮箱 / 163 邮箱 / Gmail** 作为发信端，而把 Outlook 设为收件邮箱（`MAIL_TO`）。

---

### 第 5 步：获取 Google AI Studio 免费 API Key（可选）

> 不配置 `GEMINI_API_KEY` 也完全可以正常使用：看板和邮件会自动采用内置「规则引擎兜底」输出明确的操作建议。

1. 使用 Google 账号访问 [Google AI Studio](https://aistudio.google.com/)。
2. 点击左侧 **Get API key** → **Create API key**。
3. 将生成的 Key 复制填入 GitHub Secret `GEMINI_API_KEY`。

---

### 第 6 步：在 Actions 页面手动触发一次验收测试

1. 回到你的 GitHub 仓库，点击顶部 **Actions** 标签页。
2. 如果页面提示 workflows 尚未启用，点击绿色按钮 **I understand my workflows, go ahead and enable them**。
3. 在左侧选择监控工作流（Monitor Workflow），点击右侧 **Run workflow** 下拉按钮。
4. 将 **`force_email`** 选项切换为 **`true`**，然后点击绿色 **Run workflow** 按钮。
5. 等待约 1–2 分钟运行变绿 ✅：
   - 你的 `MAIL_TO` 邮箱应该会收到一封包含当前信号灯、AI/规则解读、都市圈列表及“打开浏览器看板”按钮的测试邮件；
   - 随后 GitHub Pages 也会自动发布最新数据，打开 `DASHBOARD_URL` 即可看到完整的美国交互式监控看板！

---

## 四、个性化定制指南（匹配你的店铺与物流）

系统提供两份纯 JSON 配置文件，你可以直接在 GitHub 网页端点击 **铅笔图标（Edit）** 修改并提交，无需写任何代码：

### 1. 修改品类、配送提前期与预算话术：`src/config/profile.json`

```json
{
  "project_title": "美国洪涝与飓风电商广告决策监控",
  "project_subtitle": "NOAA 一手气象数据驱动 · 适用 Amazon / Walmart / 独立站防汛与应急类目",
  "platforms": ["Amazon US", "Walmart", "Shopify / 独立站", "Google & Meta Ads"],
  "product_examples": [
    "吸水膨胀防洪沙袋 (Water Activated Flood Barriers)",
    "防水挡板 / 防洪门闸",
    "家用抽水泵 (Sump Pump)",
    "防水篷布 / 应急发电机 / 应急储能电源"
  ],
  "delivery_lead_days": 2,
  "golden_window_days": [2, 5],
  "budget_hints": { ... },
  "enable_price_gouging_notice": true
}
```

- **调整 `delivery_lead_days`**：
  - 如果你做 **Amazon FBA / Walmart WFS**（Prime 1–2 日达），保持 `2` 即可；
  - 如果你做 **FBM 自发货 / 独立站普通快递**（需要 3–4 天送达），建议将 `delivery_lead_days` 改为 `3` 或 `4`，并把 `golden_window_days` 同步调整为 `[3, 7]`，系统会自动把更长窗口纳入核心评分。
- **调整 `product_examples` 与 `platforms`**：改成你店铺实际在售的防汛/应急 SKU 名称，邮件与看板会同步展示。

### 2. 结合店铺真实出单州调整权重：`src/config/metros.json`

`src/config/metros.json` 内置了美国 45 个核心都市圈，覆盖五大电商战区（`gulf_southeast`、`northeast`、`west_coast`、`midwest_river`、`other`）：

```json
{"id": "houston_tx", "name_zh": "休斯顿都市圈", "name_en": "Houston, TX", "state": "TX", "region": "gulf_southeast", "lat": 29.7604, "lon": -95.3698, "pop_millions": 7.3, "flood_factor": 1.35, "custom_weight": 1.0}
```

- **结合你的历史出单数据修改 `custom_weight`**：
  - 例如你的防洪沙袋 40% 订单来自 **休斯顿（TX）** 和 **迈阿密/坦帕（FL）**，可以把对应城市的 `"custom_weight"` 从 `1.0` 调高到 `1.3` ~ `1.5`；
  - 如果你的海外仓目前某个地区断货或基本不出单，可以把该城市的 `"custom_weight"` 调低至 `0.5` ~ `0.7`。

---

## 五、合规免责与风险提示

1. **平台 Price Gouging（灾期哄抬物价）红线合规提醒**
   - 在美国各州宣布紧急状态或 NOAA 发布重大飓风/洪水预警期间，**Amazon、Walmart 等平台会对防汛沙袋、发电机、抽水泵、篷布等应急物资启动严格的价格波动监控**。
   - **切勿在红灯加投期间大幅提价**，以免触发商品下架、Buy Box 丧失甚至账号冻结审核。正确的放大利润方式是：**维持日常稳定售价，通过精准抢占提前 2–5 天的搜索流量实现销量与自然排名跃升**。
2. **气象预报与商业决策免责声明**
   - 本项目所有气象数据均实时抓取自美国 NOAA（WPC / CPC / NHC / NWS）公开接口，仅供参考与电商广告排期辅助，**不构成任何生命财产安全预警、应急疏散指令或投资承诺**。
   - 气象模型存在动态修正可能，高预算加投前请务必核实自身店铺在途/可售库存深度及最新官方气象原文。

---

## 六、开源协议

本项目基于 [LICENSE](./LICENSE) 开源协议发布，欢迎 Star、Fork 并根据自身类目需求二次定制。
