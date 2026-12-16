# DevFlow AI · 第一阶段

本地开发工作台。现阶段只检查 FastAPI 和 PostgreSQL 的连接，不需要 GitHub 账号或模型密钥。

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

## 请求怎么走

1. `frontend/app/page.tsx` 显示导航栏和状态卡片。`lib/use-health.ts` 在打开页面、每 30 秒、点击“立即检查”时发起检查。
2. `frontend/lib/health.ts` 请求同源的 `/api/health`。Next.js 在 `app/api/health/route.ts` 转发到 FastAPI 的 `/health`。
3. `backend/app/main.py` 注册路由。`app/api/health.py` 调用 `app/db/connection.py`，通过 SQLAlchemy 向 PostgreSQL 执行 `SELECT 1`。
4. 页面根据结果更新状态和检查记录。总耗时是浏览器往返时间，数据库耗时只计算获取连接和执行查询的时间。记录仅存在当前页面，保留最近 20 条。

## 手动验收

在项目根目录另开一个终端。每一步完成后，在页面点“立即检查”。

| 操作 | 预期页面 | 前端 /api/health |
| --- | --- | --- |
| 正常启动 | 后端在线，数据库在线 | 200 |
| `docker compose stop postgres` | 后端在线，数据库离线 | 503 |
| `docker compose up -d --wait postgres` | 两项恢复在线 | 200 |
| 后端终端按 Ctrl+C | 后端离线，数据库未知 | 502 |
| 重新启动后端 | 两项恢复在线 | 200 |

后端断开后，页面无法判断数据库是否在线，所以显示“未知”。进入“检查记录”可查看本次打开页面以来的检查结果。

## 配置和检查

- 根目录 .env 由 Compose 和后端共用。数据库默认只监听本机 55432，端口冲突时改 POSTGRES_PORT，重新运行 Compose 并重启后端。账号、密码和库名在首次初始化数据卷时生效。
- 数据库迁移与启动后端是两步。迁移 0001 创建 devflow 命名空间，不预建业务表。健康检查只检测连接，不代表迁移已执行。
- 在 backend 下运行 `.venv/bin/alembic current` 应显示 `0001 (head)`。回退一步用 `.venv/bin/alembic downgrade -1`，恢复用 `.venv/bin/alembic upgrade head`。
- 后端单元测试：在 backend 下运行 `.venv/bin/python -m unittest discover -s tests -v`。
- 前端检查：在 frontend 下运行 `npm run typecheck && npm run build`。
