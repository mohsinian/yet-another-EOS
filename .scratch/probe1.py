import os
from datetime import UTC, datetime

from pydantic import BaseModel
from pydantic_settings import BaseSettings


class S(BaseSettings):
    database_url: str = "postgresql+asyncpg://eos:eos@localhost:55432/eos"
    app_now: datetime = datetime(2026, 11, 11, 15, 0, tzinfo=UTC)
    app_clock: str = "anchored"


os.environ["APP_NOW"] = "2026-11-11T15:00:00Z"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://from-env/x"
s = S()
print("env app_now:", repr(s.app_now), "url:", s.database_url)
s2 = S(database_url="postgresql+asyncpg://from-init/y")
print("init kwarg vs env url:", s2.database_url)
s3 = S.model_validate({"database_url": "postgresql+asyncpg://from-validate/z"})
print("model_validate url:", s3.database_url, "app_now:", repr(s3.app_now))
del os.environ["APP_NOW"]
print("no env app_now:", repr(S().app_now))
try:
    S(app_now="2026-11-11T15:00:00")
except Exception as e:
    print("naive rejected:", type(e).__name__, str(e).splitlines()[1:3])
try:
    S(app_now="2026-11-11T10:00:00-05:00")
except Exception as e:
    print("offset rejected?", type(e).__name__)
else:
    print("offset ok:", S(app_now="2026-11-11T10:00:00-05:00").app_now)


class M(BaseModel):
    now: datetime


m = M(now=datetime(2026, 11, 11, 15, 0, tzinfo=UTC))
print("model_dump_json:", m.model_dump_json())
print("serialize json:", M.model_serializer(m, mode="json"))

import fastapi
import fastapi.responses as r

print("fastapi", fastapi.__version__, [n for n in dir(r) if "Response" in n])
