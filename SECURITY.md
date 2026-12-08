# Security Policy / 安全规范

## 1. Secret Management Rules / 密钥与敏感信息严禁泄露

- **Never commit `.env`** or any file containing real `GEMINI_API_KEY`, `SMTP_PASS`, `NOTIFY_*` webhook URLs, signing secrets, Bot tokens, or email addresses. `.env` is ignored in `.gitignore` by default — always verify `git status` before committing.
- **Never dump environment variables in GitHub Actions logs**: do not run `env`, `printenv`, `set`, or `echo ${{ secrets.* }}` inside workflow steps.
- **Sanitized Logging**: notification dispatchers and CLI logs must only output channel names, delivery counts, and HTTP status codes — never raw webhook URLs, query-string tokens, or authorization headers.
- **Least-Privilege GitHub Actions**: workflows only request the minimum permissions needed (`contents: write`, `pages: write`, `id-token: write` for monitor & Pages deploy; `contents: read` for CI tests).

## 2. Reporting a Vulnerability / 漏洞与安全问题报告

If you discover a security vulnerability (such as secret exposure, XSS in `docs/`, or injection in notification templates):

1. **Do not** open a public issue with exploit details or leaked credentials.
2. Rotate any exposed API keys, SMTP app passwords, or webhook URLs immediately.
3. Report the issue privately via **GitHub Security Advisories** ("Security" tab -> "Report a vulnerability") or contact the repository maintainer directly with reproduction steps and affected file paths.

We aim to acknowledge security reports within 72 hours and release a fix promptly.
