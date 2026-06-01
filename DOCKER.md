# 本地 Docker 一键启动

用 Docker 在本地把整套系统跑起来：**FastAPI 后端（自带前端） + PostgreSQL**。
AI 模型走外部 API（阿里百炼 qwen），不在本地起模型，只需要填好 API Key。

## 组成

| 服务 | 作用 | 默认 |
|------|------|------|
| `web` | FastAPI 后端 + `static/` 前端，监听容器内 8000 | 启动 |
| `db`  | PostgreSQL 16，数据存到命名卷 `pgdata`（重启不丢） | 启动 |
| `bot` | 挂机引擎（古人自动群聊），产物 `chat_records.json` 当前新网站不读 | **不启动**，需 `--profile bot` |

## 第一次使用（3 步）

```bash
# 1. 准备环境变量（.env 已被 gitignore，不会提交）
cp env.docker.example .env
#    然后编辑 .env，至少填入 WEB_API_KEY / DASHSCOPE_API_KEY（阿里百炼）
#    和 ADMIN_ANALYTICS_KEY、AUTH_SECRET

# 2. 启动
docker compose up        # 前台看日志；加 -d 可后台运行

# 3. 打开
#    http://localhost:8002
```

数据库表会在首次请求时自动创建（代码里是 `CREATE TABLE IF NOT EXISTS`），**无需手动建表或迁移**。

## 常用命令

```bash
docker compose up -d            # 后台启动 web + db
docker compose logs -f web      # 看后端日志
docker compose down             # 停止（数据保留在 pgdata 卷里）
docker compose down -v          # 停止并删除数据库数据（慎用）
docker compose --profile bot up # 额外启动挂机 bot（需在 .env 配 ROUTERLINK_API_KEY）
docker compose build            # 改了 requirements.txt 后重建镜像
```

## 说明

- **热重载**：`docker-compose.yml` 把项目目录挂载进容器并用 `uvicorn --reload`，改 `api.py` / `static/` 即时生效，不用重建镜像。
- **数据库地址**：compose 已自动注入 `DATABASE_URL=postgresql://app:app@db:5432/history`，无需在 `.env` 里设。用上真正的 Postgres 后，就不会再退回那个“重启丢数据”的 SQLite。
- **登录测试**：本地没有邮件服务时，`.env` 里 `AUTH_EMAIL_DEV_MODE=true` 才能测邮箱验证码登录（验证码会直接出现在接口返回里——**仅限本地**，线上务必关闭）。
- **bot 的特殊性**：它走的是另一套外部端点（world3 router），需要单独的 `ROUTERLINK_API_KEY`，且产物只被旧版 Streamlit 使用，新网站用不到，所以默认不启动。

## 想跑“类线上”模式（不挂载源码、不热重载）

把 `docker-compose.yml` 里 web 服务的 `volumes:` 那行和 `--reload` 去掉，再 `docker compose up --build`，此时跑的是镜像里打包的代码。
