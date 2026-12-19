import os

# app.config reads DATABASE_URL at import time. The engine is created lazily,
# so this URL is never connected to; no real database is touched in tests.
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost:5432/test")
