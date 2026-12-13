"""Командная строка загрузки: повторный запуск, --clean, отдельная база для bench."""

import csv
import uuid
from pathlib import Path

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.pool import NullPool

from app import cli
from app.cli import main
from app.seed.generate import generate_demo
from app.settings import MigratorSettings
from builders import row_count
from dbkit import HEAD, drop_database

OPERATIONAL = ("bookings", "tickets", "payments")


def operational_counts(engine: Engine) -> dict[str, int]:
    with engine.connect() as conn:
        return {table: row_count(conn, table) for table in OPERATIONAL}


def analytics_ready(engine: Engine) -> bool:
    """Материализованное представление выручки заполнено."""
    with engine.connect() as conn:
        return row_count(conn, "mv_route_revenue") > 0


def test_seed_demo_twice_does_not_duplicate_data(
    scratch_dir: Path, mig_engine: Engine, db_name: str, monkeypatch, capsys
):
    monkeypatch.setenv("DB_NAME", db_name)
    monkeypatch.setattr(cli, "REJECTS_DIR", scratch_dir)  # отчёт об отказах — во временную папку
    expected = {
        table: count
        for table, count in generate_demo().counts().items()
        if table in OPERATIONAL
    }

    assert main(["seed", "demo"]) == 0
    assert operational_counts(mig_engine) == expected
    assert analytics_ready(mig_engine)  # отчёт «Топ маршрутов» готов сразу после загрузки
    assert main(["seed", "demo"]) == 0
    assert "уже загружены" in capsys.readouterr().out
    assert operational_counts(mig_engine) == expected

    assert main(["seed", "demo", "--clean"]) == 0
    assert operational_counts(mig_engine) == expected
    assert analytics_ready(mig_engine)


def test_seed_bench_builds_its_own_database(
    scratch_dir: Path, migrator: MigratorSettings, admin_engine: Engine, monkeypatch
):
    name = f"bench_{uuid.uuid4().hex}"
    monkeypatch.setattr(cli, "BENCH_DATABASE", name)
    monkeypatch.setattr(cli, "REJECTS_DIR", scratch_dir)
    try:
        assert main(["seed", "bench", "--scale", "0.02"]) == 0
        engine = create_engine(migrator.db_url.set(database=name), poolclass=NullPool)
        counts = operational_counts(engine)
        assert counts["tickets"] > 0
        assert analytics_ready(engine)
        with engine.connect() as conn:
            revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert revision == HEAD  # bench доводится миграциями до актуальной версии

        assert main(["seed", "bench", "--scale", "0.02"]) == 0  # база готова и заполнена
        assert operational_counts(engine) == counts
        engine.dispose()
    finally:
        drop_database(admin_engine, name)


def test_load_returns_error_code_and_writes_rejects(
    scratch_dir: Path, mig_engine: Engine, db_name: str, monkeypatch
):
    monkeypatch.setenv("DB_NAME", db_name)
    monkeypatch.setattr(cli, "REJECTS_DIR", scratch_dir)
    source = scratch_dir / "airports.csv"
    source.write_text(
        "airport_id,name,city,iata_code\n"
        "1,Шереметьево,Москва,SVO\n"
        "2,Пулково,Санкт-Петербург,mow\n",
        encoding="utf-8",
    )

    assert main(["load", "airports", str(source)]) == 1
    with mig_engine.connect() as conn:
        assert row_count(conn, "airports") == 1  # годная строка загружена, отказ — только в другой
    with next(scratch_dir.glob("rejects-*.csv")).open(encoding="utf-8", newline="") as target:
        header, *rows = list(csv.reader(target))
    assert header == ["table", "row", "reason", "data"]
    assert rows[0][:2] == ["airports", "2"]
