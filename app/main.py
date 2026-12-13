from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.db.session import make_engine

app = FastAPI(
    title="Airbooking",
    version="0.1.0",
    description="Система бронирования авиабилетов — курсовой проект по дисциплине «Базы данных»",
)
engine = make_engine()


@app.get("/health", summary="Проверка готовности сервиса")
def health():
    """Приложение живо и подключено к базе прикладной ролью."""
    try:
        with engine.connect() as conn:
            db_user, version_num = conn.execute(
                text("SELECT current_user, current_setting('server_version_num')::int")
            ).one()
    except DBAPIError:
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"status": "unavailable"},
        )
    return {"status": "ok", "db_user": db_user, "postgres_major": version_num // 10_000}
