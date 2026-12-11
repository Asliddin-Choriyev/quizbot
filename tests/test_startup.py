import pytest
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from pathlib import Path
from bot.database.db import Database, ensure_live_db
from bot.database import queries
from bot.middlewares.db_session import DatabaseMiddleware
from bot.middlewares.auth import UserMiddleware
from bot.handlers import admin_router, group_router, student_router, common_router

def test_router_assembly():
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin_router)
    dp.include_router(group_router)
    dp.include_router(student_router)
    dp.include_router(common_router)

    # Check that routers are properly registered
    sub_routers = dp.sub_routers
    assert len(sub_routers) == 4
    names = [r.name for r in sub_routers]
    assert "admin" in names
    assert "group" in names
    assert "student" in names
    assert "common" in names

@pytest.mark.asyncio
async def test_bot_startup_check(tmp_path):
    # Verify DB initialization runs cleanly on startup
    db = Database(tmp_path / "startup.db")
    await db.init()
    assert (tmp_path / "startup.db").exists()


@pytest.mark.asyncio
async def test_live_db_persists_across_seed_overwrites(tmp_path: Path, monkeypatch):
    import config

    # Even if env specifies data/quizbot.db, resolve_db_path protects against git overwrite
    monkeypatch.setenv("DB_PATH", "data/quizbot.db")
    resolved = config.resolve_db_path()
    assert resolved.name == "live_quizbot.db"

    seed_db_path = tmp_path / "quizbot.db"
    live_db_path = tmp_path / "live_quizbot.db"

    seed_db = Database(seed_db_path)
    await seed_db.init()
    async with seed_db.get_connection() as conn:
        await queries.add_allowed_user(conn, 1990112990, added_by=5606522749)

    # First boot copies seed -> live
    assert ensure_live_db(live_db_path, seed_db_path) is True
    assert live_db_path.exists()

    # Admin adds another user dynamically on the live server
    live_db = Database(live_db_path)
    async with live_db.get_connection() as conn:
        await queries.add_allowed_user(conn, 555666777, added_by=5606522749)
        assert await queries.count_users(conn) == 2

    # Simulate git pull overwriting seed_db_path -> live_db_path MUST NOT be overwritten
    assert ensure_live_db(live_db_path, seed_db_path) is False
    async with live_db.get_connection() as conn:
        assert await queries.count_users(conn) == 2
        assert await queries.is_user_whitelisted(conn, 555666777) is True

