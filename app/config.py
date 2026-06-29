import os

DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    "postgresql://neondb_owner:npg_idat8bvWf4Ok@ep-noisy-term-ah516nct-pooler.c-3.us-east-1.aws.neon.tech/pcontrol?sslmode=require&channel_binding=require",
)
SECRET_KEY = os.environ.get("SECRET_KEY", "pcontrol-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 480
SERVER_HOST = "0.0.0.0"
SERVER_PORT = int(os.environ.get("PORT", "8000"))
