# Devora · 第四阶段 · GitHub 智能分析工作台

面向本机单用户。同步 GitHub 的 Issue、PR 和 CI 记录，手动触发问题分析、代码审查和失败诊断，按仓库和条目回看结果。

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

下次启动：保留 `.env`，跳过创建虚拟环境和安装依赖的步骤。停止时分别按 Ctrl+C，再在根目录执行 `docker compose stop`。本项目使用独立卷，停止服务不清空数据。

## GitHub Token 与权限

- `.env.example` 提供可选的 `GITHUB_TOKEN`。真实值只能放在根目录 `.env` 中，后端通过 `SecretStr` 读取并以 Bearer Token 调用 GitHub API，不会经浏览器传递，也不会入库；修改后需重启后端生效。
- 留空时仅访问公开仓库。如需接入私有仓库或提高限额，请使用最小范围的只读 Token，并授予目标仓库以下读取权限：`Metadata`、`Issues`、`Pull requests`、`Actions`（均为 Read-only）。
- 本项目不向 GitHub 写入任何数据。分析结果和评论草稿仅保存在本地，不会自动发布。

## 第四阶段：配置与验收

已有第三阶段环境：在 `backend` 执行 `.venv/bin/alembic upgrade head`，重启前后端。若使用生产构建，先在 `frontend` 执行 `npm run build`。不需要安装新的项目依赖。

在项目根目录 `.env` 配置以下三项，保存后重启后端。模型需支持 OpenAI 兼容的 Chat Completions 和 `response_format: json_object`。未配置时分析接口返回 503，浏览、同步和历史查询仍可用。

```dotenv
LLM_BASE_URL=https://your-provider.example/v1
LLM_MODEL=your-model
LLM_API_KEY=your-key
```

仅本地回环地址允许 HTTP 和无密钥模式。模型配置仅从后端读取；不要将密钥提交到版本库。点击分析才会把相应的标题、正文、标签、变更及评论片段或失败任务和日志摘录发送至所配模型。程序按规则过滤常见凭据，不能保证识别所有敏感数据，私有项目请选用可信的模型服务。

1. 展开已同步的 Issue，点击「开始分析」，检查分类、优先级、复杂度、负责方向和下一步。
2. PR 先点「同步变更」再分析，确认风险、审查建议和评论草稿。最多审查前 10 个文件（每个 patch 1200 字符）与前 8 条评论。
3. 对失败的 CI 点「同步任务」再诊断（旧版记录需重新同步以获取 Job ID）。最多读取 3 个失败任务的日志，单个超过 4 MiB 或下载失败时不采用该份日志，并显示证据不足的提示。仅把提取的错误摘要传给模型，不保存原始日志。
4. 重新打开详情只读历史，不消耗模型额度；点击「重新分析」新增记录，历史下拉可切换。同步导致本地原始记录变化时，旧结果标为「已过期」。分析期间记录变化返回 409，不写入错误版本。

三个模块共用路径前缀 `/api/repos/{repo_id}/{slug}/{number}`（slug 与同步接口一致）：

- `POST /analyze` 无需请求体。成功返回 `id, result, model, total_tokens, elapsed_ms, created_at, warnings, stale`。用量来自服务商，缺失时为 null；耗时指模型请求含重试和校验。配置缺失、模型超时、限流和响应格式异常分别返回 503、504、429、502，不覆盖历史。
- `GET /analyses?before={id}` 返回 `{items, has_more}`，按 ID 倒序每页 10 条。第一页省略 before，下一页传上一页最后一个 ID。

后端调用顺序：`api/activity.py` 为三个业务路由注册接口 → `services/analysis.py` 读取本地快照 → `services/agents/` 筛选证据 → `services/llm/client.py` 请求模型 → `structured_outputs.py` 按 `schemas/analysis.py` 校验 → 核对快照并写入分析记录。

真实模型冒烟测试（可选，会调用配置的模型，仅发送一条虚构的表单问题，不读仓库数据）：

```sh
cd backend
RUN_LIVE_LLM=1 .venv/bin/python -m unittest discover -s tests -p test_analysis.py -k test_live_issue -v
```

## 功能与接口

前端保留原有健康检查与“检查记录”（打开页面、每 30 秒或点击“立即检查”时经同源 `/api/health` 转发至后端 `/health` 执行 `SELECT 1`，记录仅存当前页面最近 20 条），并在仓库工作台提供 `Issues`、`Pull Requests`、`CI` 三个模块入口（前端路由 `/repos/[repoId]/[section]`）。

### 仓库管理接口

- `GET /api/github/repos/{owner}/{repo}`：仅向 GitHub 查询仓库元数据，不入库。
- `POST /api/repos/connect`：提交 `{"url":"https://github.com/spring-projects/spring-boot"}` 接入仓库；新增返回 `201`，重复接入返回 `200`。
- `GET /api/repos`：返回已接入仓库列表，按本地 `id` 降序排列（不保存 Star）。
- `GET /api/repos/{repo_id}`：按本地 ID 查询已接入仓库详情；不存在返回 `404`。
- `POST /api/repos/{repo_id}/sync`：按本地 ID 手动同步仓库元数据，按稳定的 `github_id` 更新记录；失败时保留旧数据。

### 协作模块接口（第三阶段）

路径前缀为 `/api/repos/{repo_id}/{slug}`，其中 `repo_id` 为本地正整数 ID（非 `github_id`），`{slug}` 为 `issues`、`pull-requests` 或 `ci`。CI 条目的 `{number}` 使用稳定的 GitHub run ID（非 `run_number`）。

- `GET /api/repos/{repo_id}/{slug}?q=&state=&page=1&page_size=10`：查询本地记录。`q` 最长 100 字符（按标题、作者子串匹配，或按 `number`/`#number` 正整数精确匹配）；`state` 留空表示全部，否则精确匹配；`page_size` 范围 `1..100`。返回 `{items, total, page, page_size}`。
- `GET /api/repos/{repo_id}/{slug}/{number}`：读取本地详情（含 `body`、`meta` 与已拉取的 `extra`），不访问远端。
- `POST /api/repos/{repo_id}/{slug}/sync?limit=30`：手动同步最近窗口（`limit` 范围 `1..100`，默认 `30`），原子 upsert 后返回 `{synced}`。
- `POST /api/repos/{repo_id}/{slug}/{number}/sync`：仅支持 `pull-requests` 与 `ci`，按需从 GitHub 拉取变更文件与审查评论（PR）或作业与步骤（CI），持久化后返回最新详情。

### 同步边界与错误处理

- 仅支持手动同步，不做后台定时轮询。
- 拉取最近窗口默认为 `30` 条符合条件的记录；GitHub 分页最多读取 `10` 页，若因页数上限仍无法完成符合条件的 Issues 窗口拉取，将直接失败并返回错误提示。
- 采用原子 upsert 更新，不删除本地已有记录；远端删除或超出最近窗口的历史数据仍保留在本地。
- 详情默认直接读取本地数据库；PR 的变更文件/审查评论、CI 的作业/步骤仅在点击按需拉取后写入 `extra`。每类最多保存 `100` 条，`patch` 最多 `4000` 字符，超限时标记 `truncated: true`。
- GitHub `GET` 请求遇到瞬时网络错误或 `5xx` 最多重试 2 次；限流 `429` 不自动重试。所有失败返回安全的 HTTP 错误信息（`404` / `422` / `502` / `503` / `429`）。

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

仓库与协作模块验收：
1. 进入侧边栏“仓库管理”，接入仓库（如 `https://github.com/spring-projects/spring-boot`），再次添加同一仓库应返回 `200` 且不重复创建。
2. 打开仓库工作台 `/repos/{repoId}`，确认 `Issues`、`Pull Requests`、`CI` 三张卡片可点击进入对应页面。
3. 在各模块点击“同步”，确认列表展示最新记录，支持关键词（标题、作者、`#number`）、状态筛选与分页。
4. 点击列表项展开内联本地详情，确认可查看正文与元数据且不重复触发远端同步。
5. 在 `Pull Requests` 或 `CI` 详情中点击按需拉取扩展信息，确认变更文件/审查评论或作业/步骤展示正常，截断时显示提示；关闭后再次展开仍保留本地数据。

## 配置、迁移与检查

- 根目录 `.env` 由 Compose 和后端共用。PostgreSQL 默认只监听本机 `55432`，端口冲突时改 `POSTGRES_PORT`，重新运行 Compose 并重启后端。账号、密码和库名在首次初始化数据卷时生效。
- 数据库迁移与启动后端是两步。`0001` 创建 `devflow` schema，`0002` 创建 `devflow.repositories` 表，`0003` 创建 `devflow.issues`、`devflow.pull_requests`、`devflow.workflow_runs` 表，`0004` 创建 `devflow.analyses` 表。在 `backend` 下运行 `.venv/bin/alembic current` 应显示 `0004 (head)`。健康检查只检测连接，不代表迁移已执行。不要对存有数据的库执行迁移降级。
- 后端单元测试：在 `backend` 下运行 `.venv/bin/python -m unittest discover -s tests -v`。
- PostgreSQL 集成测试：通过 `RUN_DB_TESTS=1` 启用，仅可在单独的测试库中使用，切勿在存有数据的库上运行写入测试。
- 前端检查：在 `frontend` 下运行 `npm run typecheck && npm run build`。
