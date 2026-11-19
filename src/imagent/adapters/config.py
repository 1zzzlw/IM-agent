"""连接参数由宿主注入。这些类型不会读取环境变量。"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

Port = Annotated[int, Field(ge=1, le=65535)]


class ConnectionConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    enabled: bool = True


class MySQLConfig(ConnectionConfig):
    host: str = Field(default="127.0.0.1", min_length=1)
    port: Port = 3306
    user: str = Field(default="root", min_length=1)
    password: SecretStr = Field(default_factory=lambda: SecretStr(""), repr=False)
    name: str = Field(default="zzz-im-server", min_length=1)
    charset: Literal["utf8mb4"] = "utf8mb4"
    min_cached: int = Field(default=0, ge=0, le=100)
    max_cached: int = Field(default=5, ge=1, le=100)
    max_connections: int = Field(default=5, ge=1, le=100)
    blocking: bool = False
    connect_timeout: int = Field(default=5, ge=1, le=60)
    read_timeout: int = Field(default=5, ge=1, le=60)
    write_timeout: int = Field(default=5, ge=1, le=60)

    @model_validator(mode="after")
    def validate_pool(self) -> Self:
        if self.min_cached > self.max_cached or self.max_cached > self.max_connections:
            raise ValueError("连接池需满足 min_cached <= max_cached <= max_connections")
        return self


class RedisConfig(ConnectionConfig):
    host: str = Field(default="127.0.0.1", min_length=1)
    port: Port = 6379
    username: str | None = None
    password: SecretStr = Field(default_factory=lambda: SecretStr(""), repr=False)
    db: int = Field(default=0, ge=0)
    ssl: bool = False
    max_connections: int = Field(default=10, ge=1, le=100)
    socket_timeout: float = Field(default=5, gt=0, le=60)
    socket_connect_timeout: float = Field(default=5, gt=0, le=60)
    decode_responses: bool = True


class NacosConfig(ConnectionConfig):
    server_addr: str = Field(default="127.0.0.1:8848", min_length=1)
    namespace: str = ""
    service_name: str = Field(default="im-agent", min_length=1)
    group_name: str = Field(default="DEFAULT_GROUP", min_length=1)
    cluster_name: str = Field(default="DEFAULT", min_length=1)
    register_ip: str = Field(default="127.0.0.1", min_length=1)
    register_port: Port | None = None
    username: str = ""
    password: SecretStr = Field(default_factory=lambda: SecretStr(""), repr=False)
    timeout_seconds: float = Field(default=5, gt=0, le=60)
    startup_timeout_seconds: float = Field(default=15, gt=0, le=120)

    @model_validator(mode="after")
    def validate_register_address(self) -> Self:
        if self.enabled and self.register_ip in {"0.0.0.0", "::"}:
            raise ValueError("Nacos 注册地址需要使用其他服务可达的实际 IP")
        return self
