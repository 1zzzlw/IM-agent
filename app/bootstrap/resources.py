import asyncio
import logging
from contextlib import AsyncExitStack
from pathlib import Path
from typing import Protocol

from imagent.adapters.database.mysql import MySQLConnection
from imagent.adapters.database.local_sqlite import SQLiteConnection
from imagent.adapters.nacos import NacosRegistration
from imagent.adapters.redis import RedisConnection
from imagent.contracts import DependencyUnavailable

from .settings import PROJECT_ROOT, Settings

logger = logging.getLogger(__name__)


class Connection(Protocol):
    async def start(self) -> None: ...
    async def ping(self) -> bool: ...
    async def close(self) -> None: ...


class Resources:
    """宿主独占的外部资源，先连接数据服务，最后注册 Nacos，反序释放。"""

    def __init__(self, connections: dict[str, Connection | None]):
        self.connections = connections
        self._stack: AsyncExitStack | None = None

    async def start(self) -> None:
        if self._stack is not None:
            return
        stack = AsyncExitStack()
        try:
            for name, connection in self.connections.items():
                if connection is None:
                    logger.info("%s disabled", name)
                    continue
                stack.push_async_callback(connection.close)
                try:
                    await connection.start()
                except Exception as exc:
                    logger.error("%s 启动失败，异常类型：%s", name, type(exc).__name__)
                    if isinstance(exc, DependencyUnavailable):
                        raise
                    raise DependencyUnavailable(name) from None
                logger.info("%s connected", name)
        except BaseException:
            try:
                await stack.aclose()
            except Exception as exc:
                logger.error("启动失败后的资源清理异常：%s", type(exc).__name__)
            raise
        self._stack = stack

    async def close(self) -> None:
        stack, self._stack = self._stack, None
        if stack is not None:
            await stack.aclose()

    async def health(self) -> dict[str, str]:
        async def check(name: str, connection: Connection | None):
            if connection is None:
                return name, "disabled"
            if self._stack is None:
                return name, "unavailable"
            try:
                async with asyncio.timeout(6):
                    healthy = await connection.ping()
                return name, "connected" if healthy else "unavailable"
            except Exception:
                return name, "unavailable"

        results = await asyncio.gather(
            *[check(name, connection) for name, connection in self.connections.items()]
        )
        return dict(results)


def build_resources(settings: Settings, runtime_dir: Path | None = None) -> Resources:
    runtime_dir = runtime_dir or PROJECT_ROOT / "resources" / "storage" / "nacos"
    local_sqlite = None
    if settings.local_sqlite.enabled:
        path = settings.local_sqlite.path
        if not path.is_absolute():
            path = PROJECT_ROOT / path
        # 正式 SQL 只有这一份；复用库不自行定位仓库的 docs 或 resources。
        schema_sql = (
            PROJECT_ROOT / "docs/sql/sqlite/imagent_local_init.sql"
        ).read_text(encoding="utf-8")
        local_sqlite = SQLiteConnection(path, schema_sql)
    return Resources(
        {
            "sqlite": local_sqlite,
            "mysql": (
                MySQLConnection(settings.database)
                if settings.database.enabled
                else None
            ),
            "redis": (
                RedisConnection(settings.redis) if settings.redis.enabled else None
            ),
            "nacos": (
                NacosRegistration(settings.nacos, runtime_dir)
                if settings.nacos.enabled
                else None
            ),
        }
    )
