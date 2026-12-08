# Contributing Guide / 贡献指南

Thank you for contributing to **US Flood & Hurricane E-Commerce Ad Decision Monitor**!
感谢参与 **美国洪涝与飓风电商广告决策监控** 开源项目！

---

## 1. Local Development Setup / 本地开发环境

- **Prerequisites**: Python 3.11+ and Node.js 20+ (for frontend JS syntax checks).
- **Install dependencies**:
  ```bash
  pip install -r requirements.txt -r requirements-dev.txt
  cp .env.example .env
  ```
- **Dry-run the full NOAA pipeline locally** (writes compact JSON into `docs/data/` and an HTML preview into `scratch/email_preview.html` without sending real alerts):
  ```bash
  python -u -m src.main --dry-run-email
  ```
- **Preview the web dashboard locally**:
  ```bash
  python -m http.server 8000 --directory docs
  ```

## 2. Running Tests & Checks / 测试与代码检查

Run both checks before opening a Pull Request:

```bash
python -m pytest -v
node --check docs/app.js
```

## 3. Customizing Metros & Business Profile / 自定义城市与业务档案

- **`src/config/metros.json`**: Customize the monitored US metropolitan areas (`lat`, `lon`, `pop_millions`, `flood_factor`, `custom_weight`).
- **`src/config/profile.json`**: Customize `delivery_lead_days`, `golden_window_days`, `platforms`, `product_examples`, `platform_routing`, and `compliance_guardrails` (Price Gouging 10%–20% caps & FBM LSR protection).

## 4. Adding a New Notification Channel / 新增推送通道

All notification channels live under `src/notify/channels/` and use Python stdlib `urllib` (zero extra runtime dependencies):

1. Subclass `BaseNotifier` (`name`, `is_configured(env)`, `send(payload, env)`).
2. Use `serialize_json_utf8(...)` and `truncate_utf8_bytes(...)` from `src/notify/models.py` for UTF-8 safety.
3. Register the channel in `build_default_channels()` inside `src/notify/channels/__init__.py`.
4. Document its `NOTIFY_*` environment variables in `.env.example` and wire them in `.github/workflows/monitor.yml`.
5. Add unit tests (mocked HTTP, zero live calls) in `tests/test_notify.py`.

## 5. Coding Standards / 代码规范

- Always specify `encoding="utf-8"` when reading or writing text files in Python.
- Keep `src/geo.py` Douglas-Peucker simplification pure Python (zero heavy geospatial deps) and never simplify raw polygons passed to `metro_hits_geometry()`.
- Never print or log webhook URLs, tokens, SMTP passwords, or API keys.
