"""Служебные операции с базой: создать базу, применить миграции.

Ими пользуются загрузка данных и замеры — всё, что работает от роли миграций.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import URL, Engine, create_engine, text
from sqlalchemy.pool import NullPool

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOCK_TIMEOUT_MS = 5000  # почему параметром libpq, а не командой SET — в alembic/env.py


def migrate(url: URL, revision: str = "head") -> None:
    """Применяет миграции так же, как `alembic upgrade`, но к указанной базе."""
    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    engine = create_engine(
        url,
        poolclass=NullPool,
        connect_args={"options": f"-c lock_timeout={LOCK_TIMEOUT_MS}"},
    )
    with engine.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, revision)
    engine.dispose()


def ensure_database(admin_url: URL, name: str) -> None:
    """Создаёт базу, если её нет. Владельцем становится роль, выполняющая команду."""
    engine = _admin_engine(admin_url)
    with engine.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}
        ).first()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    engine.dispose()


def drop_database(admin_url: URL, name: str) -> None:
    """Удаляет базу, отключив её клиентов: временные базы не должны оставлять следов."""
    engine = _admin_engine(admin_url)
    with engine.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    engine.dispose()


def _admin_engine(admin_url: URL) -> Engine:
    """Подключение к служебной базе postgres: в ней создаются и удаляются базы."""
    return create_engine(
        admin_url.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=NullPool
    )
