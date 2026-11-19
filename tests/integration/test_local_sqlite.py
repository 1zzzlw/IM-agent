import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient

from app.bootstrap.resources import build_resources
from app.bootstrap.settings import PROJECT_ROOT, Settings
from app.server import create_app
from imagent.adapters.database.local_sqlite import SQLiteConnection

SCHEMA_SQL = (PROJECT_ROOT / "docs/sql/sqlite/imagent_local_init.sql").read_text(encoding="utf-8")


class SQLiteTests(unittest.IsolatedAsyncioTestCase):
    async def test_initialization_creates_tables_and_keeps_existing_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runtime" / "cache.sqlite3"
            adapter = SQLiteConnection(path, SCHEMA_SQL)
            self.assertFalse(path.exists())
            await adapter.start()
            self.assertTrue(await adapter.ping())
            with closing(sqlite3.connect(path)) as connection:
                self.assertEqual(connection.execute("PRAGMA journal_mode").fetchone()[0], "wal")
                connection.execute(
                    "INSERT INTO imagent_local_cache "
                    "(user_id, character_id, cache_kind, cache_key, source_version, payload_json, expires_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    ("u", "c", "recent_window", "conversation-1", 1, '{"text":"保留这条缓存"}', "2999-01-01T00:00:00+08:00"),
                )
                connection.commit()
            await adapter.close()
            await adapter.start()
            with closing(sqlite3.connect(path)) as connection:
                row = connection.execute("SELECT payload_json, created_at FROM imagent_local_cache").fetchone()
                self.assertIn("保留这条缓存", row[0])
                self.assertTrue(row[1].endswith("+08:00"))
            await adapter.close()

    async def test_invalid_schema_rolls_back_partial_tables(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "cache.sqlite3"
            adapter = SQLiteConnection(path, "BEGIN IMMEDIATE; CREATE TABLE partial (id INTEGER); INVALID SQL; COMMIT;")
            with self.assertRaises(sqlite3.OperationalError):
                await adapter.start()
            self.assertFalse(await adapter.ping())
            with closing(sqlite3.connect(path)) as connection:
                self.assertEqual(connection.execute("SELECT name FROM sqlite_master WHERE name='partial'").fetchall(), [])


class SQLiteHostTests(unittest.TestCase):
    def settings(self, path: Path, enabled: bool = True):
        return Settings(
            _env_file=None, local_sqlite={"path": path, "enabled": enabled},
            database={"enabled": False}, redis={"enabled": False}, nacos={"enabled": False},
        )

    def test_host_initializes_sqlite_and_detects_missing_database(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runtime" / "cache.sqlite3"
            app = create_app(self.settings(path))
            self.assertFalse(path.exists())
            with TestClient(app) as client:
                self.assertEqual(client.get("/health/ready").json()["dependencies"]["sqlite"], "connected")
                self.assertTrue(path.exists())
                # 探测连接都已关闭，删除文件后检查不能重建空库冒充就绪。
                path.unlink()
                self.assertEqual(client.get("/health/ready").status_code, 503)
                self.assertFalse(path.exists())

    def test_disabled_sqlite_does_not_create_directories(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "runtime" / "cache.sqlite3"
            settings = self.settings(path, enabled=False)
            with TestClient(create_app(settings)) as client:
                self.assertEqual(client.get("/health/ready").json()["dependencies"]["sqlite"], "disabled")
            self.assertFalse(path.parent.exists())
            resources = build_resources(self.settings(Path("resources/storage/runtime/imagent-cache.sqlite3")))
            self.assertEqual(resources.connections["sqlite"].path, PROJECT_ROOT / "resources/storage/runtime/imagent-cache.sqlite3")
