# 贡献指南

感谢关注并参与 **AtomicReq**！我们欢迎来自所有开发者的 Bug 反馈、文档改进与 Pull Request。

## 本地开发环境

1. **Fork 并克隆** 本仓库。
2. **启动 PostgreSQL 17**：
   ```bash
   sh scripts/pg_up.sh
   ```
3. **配置环境变量**：
   ```bash
   cp .env.example .env
   ```
4. **安装依赖**：
   ```bash
   uv sync
   npm ci --ignore-scripts
   npm ci --prefix apps/web-next
   npm ci --prefix apps/agents
   ```
5. **启动前后端开发服务**：
   - 后端：`cd apps/api && uv run uvicorn app.main:app --reload --port 8000`
   - 前端：`cd apps/web-next && npm run dev`

## 提交前自检

提 PR 前请确保相关检查全部通过：

```bash
# 后端
uv run ruff check apps/api
uv run ruff format --check apps/api
uv run pyright
cd apps/api && uv run pytest

# 前端与智能体
npx biome check apps/web-next apps/agents
cd apps/web-next && npx tsc -p tsconfig.app.json --noEmit && npm run lint:ui
cd apps/agents && npx tsc --noEmit

# 仓库规则
git ls-files -z -- apps/api apps/web-next/src apps/agents | xargs -0 python3 scripts/check_file_size.py
semgrep scan --config .semgrep/rules --error
```

## Pull Request 约定

- 每个 PR 尽量只解决一个明确的问题。
- 严禁提交 `.env` 文件、API 密钥、本机私有路径或运行期数据（`data/`、`var/`）。
- 提交信息请使用清晰的中文描述。
- 若改动对外行为或配置项，请同步更新 `README.md` / `README_EN.md` 与对应测试。

## 开源协议

向本项目提交代码即表示你同意你的贡献遵循 [MIT License](LICENSE)。
