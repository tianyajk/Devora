# DevFlow AI · 第二阶段仓库工作台

面向本机单用户的本地开发工作台，保留基础健康检查，并支持 GitHub 仓库元数据查询、接入、列表展示与手动同步。

## 首次启动（macOS / Linux）

先启动 Docker Desktop，准备好 Python 3.12+ 和 Node.js 22+。以下命令在项目根目录运行。

**终端 1：数据库、迁移、后端**

```sh
cp -n .env.example .env
docker compose up -d --wait
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**终端 2：前端**

```sh
cd frontend
npm ci
npm run dev
```

打开 [工作台](http://127.0.0.1:3000)、[健康检查](http://127.0.0.1:8000/health) 或 [API 文档](http://127.0.0.1:8000/docs)。

下次启动：保留 .env，跳过创建虚拟环境和安装依赖的步骤。停止时分别按 Ctrl+C，再在根目录执行 `docker compose stop`。本项目使用独立卷，停止服务不清空数据。

## GitHub Token 与权限

- `.env.example` 新增可选的 `GITHUB_TOKEN`。真实值只能放在根目录 `.env` 中，后端通过 `SecretStr` 读取并以 Bearer Token 调用 GitHub API，不会经浏览器传递，也不会入库；修改后需重启后端生效。
- 留空时仅访问公开仓库；如需接入私有仓库，请使用仅对目标仓库具备元数据读取权限的最小范围 Token。数据库仅保存仓库元数据，不保存 Token。

## 功能与接口

前端保留原有健康检查与“检查记录”（打开页面、每 30 秒或点击“立即检查”时经同源 `/api/health` 转发至后端 `/health` 执行 `SELECT 1`，记录仅存当前页面最近 20 条），并在侧边栏提供“仓库管理”页，支持添加仓库、刷新列表与同步。

- `GET /api/github/repos/{owner}/{repo}`：仅向 GitHub 查询仓库元数据，不入库。
- `POST /api/repos/connect`：提交 `{"url":"https://github.com/spring-projects/spring-boot"}` 接入仓库；新增返回 `201`，重复接入返回 `200`。
- `GET /api/repos`：返回已接入仓库列表，按本地 `id` 降序排列（不保存 Star）。
- `POST /api/repos/{repo_id}/sync`：按本地 ID 手动同步，向 GitHub 查询最新信息并按稳定的 `github_id` 更新记录；失败时保留旧数据。
- 重试规则：GitHub `GET` 请求遇到瞬时网络错误或 `5xx` 最多重试 2 次；限流 `429` 不自动重试。

## 手动验收

在项目根目录另开一个终端。健康检查验收中，每一步完成后在页面点“立即检查”。

| 操作 | 预期页面 | 前端 /api/health |
| --- | --- | --- |
| 正常启动 | 后端在线，数据库在线 | 200 |
| `docker compose stop postgres` | 后端在线，数据库离线 | 503 |
| `docker compose up -d --wait postgres` | 两项恢复在线 | 200 |
| 后端终端按 Ctrl+C | 后端离线，数据库未知 | 502 |
| 重新启动后端 | 两项恢复在线 | 200 |

后端断开后，页面无法判断数据库是否在线，所以显示“未知”。进入“检查记录”可查看本次打开页面以来的检查结果。

仓库工作台验收：进入侧边栏“仓库管理”页，添加仓库（如 `https://github.com/spring-projects/spring-boot`）、点击“刷新列表”确认按本地 ID 降序展示，再次添加同一仓库返回 `200` 且不重复创建记录，点击“同步”可按本地 ID 拉取最新元数据。

## 配置、迁移与检查

- 根目录 `.env` 由 Compose 和后端共用。PostgreSQL 默认只监听本机 `55432`，端口冲突时改 `POSTGRES_PORT`，重新运行 Compose 并重启后端。账号、密码和库名在首次初始化数据卷时生效。
- 数据库迁移与启动后端是两步。项目已有 `0001` 迁移创建 `devflow` schema，`0002` 迁移创建 `devflow.repositories` 表。在 `backend` 下运行 `.venv/bin/alembic current` 应显示 `0002 (head)`。健康检查只检测连接，不代表迁移已执行。不要对存有数据的库执行迁移降级。
- 后端单元测试：在 `backend` 下运行 `.venv/bin/python -m unittest discover -s tests -v`。
- PostgreSQL 集成测试：通过 `RUN_DB_TESTS=1` 启用，仅可在单独的测试库中使用，切勿在存有数据的库上运行写入测试。
- 前端检查：在 `frontend` 下运行 `npm run typecheck && npm run build`。
