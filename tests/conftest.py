import os

# api.py 在 import 时构造 AsyncOpenAI 客户端，需要 key 才能 import。
os.environ.setdefault("DASHSCOPE_API_KEY", "test-dummy")
os.environ.setdefault("WEB_API_KEY", "test-dummy")
os.environ.setdefault("ADMIN_ANALYTICS_KEY", "test-admin-key")
os.environ.setdefault("AUTH_SECRET", "test-secret")
