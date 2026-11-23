import asyncio
import json
from datetime import UTC, datetime
from typing import Literal

import fastapi
import fastapi.responses as r
import httpx
from fastapi import FastAPI
from pydantic import BaseModel


class Health(BaseModel):
    status: Literal["ok"]
  # deliberately odd indentation to check formatter
    now: datetime


print("fastapi", fastapi.__version__, [n for n in dir(r) if "Response" in n])

app = FastAPI()


@app.get("/h")
async def h() -> Health:
    return Health(status="ok", now=datetime(2026, 11, 11, 15, 0, tzinfo=UTC))


@app.get("/h2", response_model=Health)
async def h2() -> Health:
    return {"status": "ok", "now": datetime(2026, 11, 11, 15, 0, tzinfo=UTC)}


print("default_response_class:", app.router.default_response_class)


async def main():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        for p in ("/h", "/h2"):
            resp = await c.get(p)
            print(p, resp.status_code, resp.text)
    print(json.dumps(app.openapi()["paths"]["/h"]["get"]["responses"], indent=1)[:600])


asyncio.run(main())
