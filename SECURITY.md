# 安全策略

## 报告安全漏洞

如果你在 **AtomicReq** 中发现安全漏洞，请**不要**直接在公开 Issue 中披露。

请通过 GitHub 仓库的 **Security → Report a vulnerability**（私密漏洞报告）提交，并尽可能附带：

- 漏洞现象与潜在影响说明
- 复现步骤或最小复现示例
- 受影响的版本或提交记录
- 可选的修复建议

我们会尽快确认并协助完成修复与披露。

## 生产部署安全清单

在生产环境自行部署 AtomicReq 时，请务必检查：

- 设置 `ENVIRONMENT=production`，并使用强随机 `SECRET_KEY`（`python3 -c "import secrets; print(secrets.token_urlsafe(48))"`）。
- 替换 `FIRST_SUPERUSER_PASSWORD` 与数据库默认账号密码。
- 设置 `LOCAL_DEMO_ADMIN=false`。
- 妥善保管并备份 `data/`、`var/` 与 `.env`，切勿提交进代码仓库。
- 多租户部署建议创建非超级用户数据库角色，并开启 `RLS_ENABLED=true`。
