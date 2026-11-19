import asyncio
import sqlite3
from contextlib import closing
from pathlib import Path


class SQLiteConnection:
    """本地派生缓存。宿主注入路径和 SQL，导入时不创建任何文件。"""

    def __init__(self, path: Path, schema_sql: str):
        self.path = path
        self.schema_sql = schema_sql
        self._initialized = False

    def _initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=5)) as connection:
            try:
                # 正式脚本包含 WAL、foreign_keys、busy_timeout 和事务。
                # CREATE IF NOT EXISTS 只创建缺少的表/索引，不清空已有数据。
                connection.executescript(self.schema_sql)
            except BaseException:
                connection.rollback()
                raise

    async def start(self) -> None:
        if not self._initialized:
            await asyncio.to_thread(self._initialize)
            self._initialized = True

    def _ping(self) -> bool:
        # 用只读连接检测，数据库丢失时不能悄悄创建一个空文件冒充正常。
        uri = self.path.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=5)) as connection:
            tables = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name IN (?, ?)",
                ("imagent_local_cache", "imagent_local_vector_entry"),
            ).fetchall()
            return len(tables) == 2

    async def ping(self) -> bool:
        if not self._initialized:
            return False
        return await asyncio.to_thread(self._ping)

    async def close(self) -> None:
        # 每次初始化/探测都在自己的工作线程内关闭连接，不跨线程持有句柄。
        self._initialized = False
