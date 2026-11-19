from imagent.adapters.config import RedisConfig
from imagent.contracts import DependencyUnavailable


class RedisConnection:
    """Redis 仅做运行时协调/缓存，不能替代 MySQL 完整历史。"""

    def __init__(self, config: RedisConfig):
        self.config = config
        self.client = None

    async def start(self) -> None:
        if self.client is not None:
            return
        try:
            from redis.asyncio import Redis
        except ImportError:
            raise DependencyUnavailable("redis", "install_redis_extra") from None
        self.client = Redis(
            host=self.config.host,
            port=self.config.port,
            db=self.config.db,
            username=self.config.username,
            password=self.config.password.get_secret_value() or None,
            ssl=self.config.ssl,
            decode_responses=self.config.decode_responses,
            max_connections=self.config.max_connections,
            socket_connect_timeout=self.config.socket_connect_timeout,
            socket_timeout=self.config.socket_timeout,
        )
        try:
            if not await self.ping():
                raise DependencyUnavailable("redis")
        except BaseException:
            await self.close()
            raise

    async def ping(self) -> bool:
        if self.client is None:
            raise DependencyUnavailable("redis", "not_started")
        return bool(await self.client.ping())

    async def close(self) -> None:
        client, self.client = self.client, None
        if client is not None:
            await client.aclose()
