from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from imagent.adapters.config import MySQLConfig, NacosConfig, RedisConfig

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class AppConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    host: str = Field(default="127.0.0.1", min_length=1)
    port: int = Field(default=9090, ge=1, le=65535)


class LocalSQLiteConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    enabled: bool = True
    # 相对路径由宿主按项目根目录解析，不受命令行当前目录影响。
    path: Path = Path("resources/storage/runtime/imagent-cache.sqlite3")


class Settings(BaseSettings):
    # 兼容保留下来的旧 MODELS/CHAT 等环境变量；它们不参与本轮启动。
    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        extra="ignore",
        env_file_encoding="utf-8",
        hide_input_in_errors=True,
        enable_decoding=True,
    )

    app: AppConfig = Field(default_factory=AppConfig)
    database: MySQLConfig = Field(default_factory=MySQLConfig)
    local_sqlite: LocalSQLiteConfig = Field(default_factory=LocalSQLiteConfig)
    redis: RedisConfig = Field(default_factory=RedisConfig)
    nacos: NacosConfig = Field(default_factory=NacosConfig)
    # 兼容原项目的四个 Redis 平铺变量；新配置统一使用 REDIS__ 前缀。
    legacy_redis_max_connections: int | None = Field(
        default=None, validation_alias="REDIS_MAX_CONNECTIONS", exclude=True, repr=False
    )
    legacy_redis_socket_timeout: float | None = Field(
        default=None, validation_alias="REDIS_SOCKET_TIMEOUT", exclude=True, repr=False
    )
    legacy_redis_socket_connect_timeout: float | None = Field(
        default=None,
        validation_alias="REDIS_SOCKET_CONNECT_TIMEOUT",
        exclude=True,
        repr=False,
    )
    legacy_redis_decode_responses: bool | None = Field(
        default=None,
        validation_alias="REDIS_DECODE_RESPONSES",
        exclude=True,
        repr=False,
    )

    @model_validator(mode="after")
    def resolve_connection_settings(self):
        redis_values = self.redis.model_dump()
        for name in (
            "max_connections",
            "socket_timeout",
            "socket_connect_timeout",
            "decode_responses",
        ):
            legacy_value = getattr(self, f"legacy_redis_{name}")
            if legacy_value is not None and name not in self.redis.model_fields_set:
                redis_values[name] = legacy_value
        self.redis = RedisConfig.model_validate(redis_values)
        if self.nacos.register_port is None:
            self.nacos.register_port = self.app.port
        return self


def load_settings(env_file: Path | str | None = PROJECT_ROOT / ".env") -> Settings:
    """进程环境变量优先于 .env；真实配置只在启动入口显式加载。"""
    return Settings(_env_file=env_file)
