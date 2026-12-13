"""Движок SQLAlchemy для прикладной роли."""

from sqlalchemy import Engine, create_engine

from app.settings import get_settings


def make_engine() -> Engine:
    """pool_pre_ping проверяет соединение перед выдачей из пула: обрыв связи не ломает запрос."""
    return create_engine(get_settings().db_url, pool_pre_ping=True, pool_size=5, max_overflow=5)
