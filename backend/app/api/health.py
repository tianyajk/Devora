from time import perf_counter

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.db.connection import database_online

router = APIRouter()


class Health(BaseModel):
    backend: bool
    database: bool
    database_ms: int | None


@router.get("/health", responses={503: {"model": Health, "description": "数据库连接失败"}})
def health(response: Response) -> Health:
    start = perf_counter()
    online = database_online()
    elapsed = round((perf_counter() - start) * 1000)
    response.headers["Cache-Control"] = "no-store"
    if not online:
        response.status_code = 503
    return Health(backend=True, database=online, database_ms=elapsed if online else None)
