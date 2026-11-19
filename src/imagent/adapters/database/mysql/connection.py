import asyncio
from contextlib import contextmanager

from imagent.adapters.config import MySQLConfig
from imagent.contracts import DependencyUnavailable


class MySQLConnection:
    """拥有一个连接池。建表由正式 SQL 完成，启动只检查连接。"""

    def __init__(self, config: MySQLConfig):
        self.config = config
        self._pool = None

    def _create_pool(self):
        try:
            import pymysql
            from dbutils.pooled_db import PooledDB
        except ImportError:
            raise DependencyUnavailable("mysql", "install_mysql_extra") from None

        return PooledDB(
            creator=pymysql, mincached=self.config.min_cached, maxcached=self.config.max_cached,
            maxconnections=self.config.max_connections, blocking=self.config.blocking,
            host=self.config.host, port=self.config.port, user=self.config.user,
            password=self.config.password.get_secret_value(), database=self.config.name,
            charset=self.config.charset, cursorclass=pymysql.cursors.DictCursor,
            autocommit=False, connect_timeout=self.config.connect_timeout,
            read_timeout=self.config.read_timeout, write_timeout=self.config.write_timeout,
            setsession=["SET time_zone = '+08:00'"],
        )

    async def start(self) -> None:
        if self._pool is not None:
            return
        # 兼容已有配置中 min_cached > 0，建池同样放到工作线程。
        pending = asyncio.create_task(asyncio.to_thread(self._create_pool))
        try:
            self._pool = await asyncio.shield(pending)
        except asyncio.CancelledError:
            pool = await pending
            await asyncio.to_thread(pool.close)
            raise
        try:
            if not await self.ping():
                raise DependencyUnavailable("mysql")
        except BaseException:
            await self.close()
            raise

    @contextmanager
    def transaction(self):
        """给未来仓储共用的一次同步事务；在工作线程调用，不跨模型请求持有。"""
        if self._pool is None:
            raise DependencyUnavailable("mysql", "not_started")
        connection = self._pool.connection()
        try:
            with connection.cursor() as cursor:
                yield cursor
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _ping(self) -> bool:
        with self.transaction() as cursor:
            cursor.execute("SELECT 1 AS ok")
            return cursor.fetchone()["ok"] == 1

    async def ping(self) -> bool:
        return await asyncio.to_thread(self._ping)

    async def close(self) -> None:
        pool, self._pool = self._pool, None
        if pool is not None:
            await asyncio.to_thread(pool.close)
