# 时空印证系统 —— FastAPI 后端镜像
# 同一个镜像同时用于 web 服务和可选的 bot 挂机服务（命令不同）
FROM python:3.11-slim

WORKDIR /app

# 先单独拷贝依赖清单，利用 Docker 层缓存：依赖没变就不重装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 再拷贝项目代码（dev 模式下会被 compose 的卷挂载覆盖，用于热重载）
COPY . .

# 容器内统一监听 8000；对外端口由 compose 映射
EXPOSE 8000

# 默认以 web 身份启动（bot 服务在 compose 里覆盖 command）
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
