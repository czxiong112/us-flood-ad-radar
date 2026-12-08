## Summary / 变更摘要

<!-- Describe what this PR changes and why. -->

## Checklist / 提交前检查

- [ ] `python -m pytest -v` passes with 0 failures (`pytest` 全部通过)
- [ ] `node --check docs/app.js` passes with zero syntax errors (前端 JS 语法检查通过)
- [ ] No `.env`, SMTP passwords, Gemini API keys, or Webhook URLs/tokens are committed or logged (无密钥或敏感配置泄露)
- [ ] `docs/data/layers.geojson` (if updated) is compact JSON and strictly `< 200 KB` (压缩后小于 200 KB)
- [ ] File reads/writes in Python explicitly use `encoding="utf-8"` (跨平台 UTF-8 编码安全)
