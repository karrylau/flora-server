# FLoRA + Moodle 4.0.4 (All-in-Docker Server Edition)

脱敏整理后的 **FLoRA Engine + Moodle 4.0.4 + OpenAI-compatible AI 服务** 全容器化部署仓库，适合在 Ubuntu / Linux 云服务器（如 4C8G+）上通过 Docker Compose 一键拉起。

> 本仓库不包含任何真实 API Key、数据库密码、Cloudflare 隧道证书、备份或实验导出数据，所有敏感项均通过 `.env` 环境变量注入。

## 架构组件（6 容器）

| 服务 | 说明 | 内部端口 | 对外端口 |
|---|---|---|---|
| `mysql` | MySQL 8.0（持久化卷 `flora_mysql_data`） | `3306` | 仅内网 |
| `redis` | Redis 7 Alpine（持久化卷 `flora_redis_data`） | `6379` | 仅内网 |
| `kafka` | Apache Kafka 3.7.0 (KRaft) | `9092` | 仅内网 |
| `chat-service` | Python Flask AI / 规则分析服务（支持 0-Token Mock 与真实大模型） | `5000` | 仅内网 |
| `flora-backend` | Spring Boot 2.7 / Java 11 后端（多阶段构建） | `18080` | 仅内网 |
| `moodle` | Moodle 4.0.4 + Apache 反代 `/flora/`、`/myapi/`、`/ws/` | `80` | `${MOODLE_PORT:-18081}` |

## 服务器最低要求

- Linux（推荐 Ubuntu 22.04 / 24.04）
- **4 核 CPU / 8 GB 内存** 以上（建议留 20 GB+ 可用磁盘）
- 已安装 Docker 与 Docker Compose 插件（`docker compose version`）

## 快速部署（3 步）

```bash
# 1. 拉取仓库
git clone https://github.com/karrylau/flora-server.git
cd flora-server

# 2. 创建环境变量文件并修改所有密码 / API Key
cp .env.example .env
nano .env

# 3. 构建并启动全部 6 个容器（首次 Maven 编译 + 下载 Moodle 4.0.4 约需 3–6 分钟）
docker compose up -d --build
```

## 健康检查与访问

```bash
# 查看容器状态
docker compose ps

# 查看后端启动日志
docker compose logs -f flora-backend

# 验证 AI 服务健康状态
docker compose exec chat-service python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:5000/health').read().decode())"
```

- 默认访问地址：`http://<服务器IP>:18081/moodle/`
- 若通过 Nginx / Caddy / Cloudflare Tunnel 绑定 HTTPS 域名，在 `.env` 中设置：
  ```env
  PUBLIC_HOST=flora.example.com
  PUBLIC_SCHEME=https
  ```
  然后执行 `docker compose up -d moodle` 使域名配置生效。

## 切换 0-Token 演示模式 vs 真实大模型

编辑 `.env` 后执行 `docker compose up -d chat-service`：

```env
# 真实 OpenAI 兼容 API（如 OpenAI / DeepSeek / 通义 / 天翼云等）
MOCK_MODE=false
API_SWITCH=ON
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=your_real_api_key
```

## 数据库初始化提示

- 首次启动时 `DATABASE_AUTO_INIT=true` 会自动初始化表结构；数据持久化保存在 Docker 卷中，后续如需避免重复执行可改为 `DATABASE_AUTO_INIT=false`。
- 仓库内已附带 `scripts/export_flora_data.py`，导出时读取 `MYSQL_ROOT_PASSWORD` 环境变量即可。

## 目录结构

```text
flora-server/
├── docker-compose.yml          # 6 服务一键编排
├── .env.example                # 环境变量模板
├── chat_service_local/         # Python Flask AI 服务 + Dockerfile
├── FLoRA-main/                 # Java Spring Boot 后端源码 + Dockerfile + SQL
├── moodle_overlay/             # Moodle 4.0.4 config.php / Apache 反代 / 插件覆盖层
└── scripts/                    # 学习数据导出脚本
```
