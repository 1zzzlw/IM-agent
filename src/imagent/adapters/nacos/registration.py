import asyncio
import logging
from pathlib import Path

from imagent.adapters.config import NacosConfig
from imagent.contracts import DependencyUnavailable


class NacosRegistration:
    """服务发现适配器；本版不从 Nacos 拉取业务配置。"""

    def __init__(self, config: NacosConfig, runtime_dir: Path):
        self.config = config
        self.runtime_dir = runtime_dir
        self.client = None
        self._registration_attempted = False
        self._registered = False
        self._sdk_tasks: set[asyncio.Task] = set()
        self._sdk_handlers: list[logging.Handler] = []
        self._sdk_logger = None

    def _instance_params(self) -> dict:
        return {
            "service_name": self.config.service_name,
            "group_name": self.config.group_name,
            "ip": self.config.register_ip,
            "port": self.config.register_port,
            "cluster_name": self.config.cluster_name,
            "ephemeral": True,
        }

    async def start(self) -> None:
        if self._registered:
            return
        if self.config.register_port is None:
            raise ValueError("宿主必须补齐 Nacos register_port")
        try:
            from v2.nacos import (
                ClientConfigBuilder,
                NacosNamingService,
                RegisterInstanceParam,
            )
            from v2.nacos.common.constants import Constants
        except ImportError:
            raise DependencyUnavailable("nacos", "install_nacos_extra") from None

        config = (
            ClientConfigBuilder()
            .server_address(self.config.server_addr)
            .namespace_id(self.config.namespace)
            .username(self.config.username)
            .password(self.config.password.get_secret_value())
            # SDK 3.2 的 INFO 日志会输出 access token，因此只保留警告及错误。
            .timeout_ms(int(self.config.timeout_seconds * 1000))
            .log_level(logging.WARNING)
            .log_dir(str(self.runtime_dir / "logs"))
            .cache_dir(str(self.runtime_dir / "cache"))
            .load_cache_at_start(False)
            .build()
        )
        # 与 SDK 3.2 的 create_naming_service 顺序一致；先保留实例，
        # 避免工厂在连接超时后未返回对象而无法关闭已创建的 gRPC 任务。
        self._sdk_logger = logging.getLogger(Constants.NAMING_MODULE)
        previous_handlers = set(self._sdk_logger.handlers)
        previous_tasks = asyncio.all_tasks()
        try:
            try:
                self.client = NacosNamingService(config)
            finally:
                # 构造过程没有 await：新增任务只来自这个实例，包括认证和 redo。
                # SDK shutdown 没有关闭这些构造期任务和文件日志句柄。
                self._sdk_tasks = asyncio.all_tasks() - previous_tasks
                self._sdk_handlers = list(
                    set(self._sdk_logger.handlers) - previous_handlers
                )
            async with asyncio.timeout(self.config.startup_timeout_seconds):
                await self.client.grpc_client_proxy.start()
                self._registration_attempted = True
                self._registered = await self.client.register_instance(
                    RegisterInstanceParam(**self._instance_params())
                )
                if not self._registered:
                    raise DependencyUnavailable("nacos", "registration_rejected")
        except BaseException:
            try:
                await self.close()
            except Exception:
                logging.getLogger(__name__).error("Nacos 启动失败后的清理未完全成功")
            raise

    async def ping(self) -> bool:
        # SDK 返回 gRPC 当前连接状态；不是查询配置中心，也不是 HTTP 自检。
        return bool(
            self._registered and self.client and await self.client.server_health()
        )

    async def close(self) -> None:
        client, self.client = self.client, None
        attempted, self._registration_attempted = self._registration_attempted, False
        self._registered = False
        try:
            if client is not None and attempted:
                from v2.nacos import DeregisterInstanceParam

                async with asyncio.timeout(self.config.timeout_seconds):
                    removed = await client.deregister_instance(
                        DeregisterInstanceParam(**self._instance_params())
                    )
                    if not removed:
                        raise DependencyUnavailable("nacos", "deregistration_rejected")
        finally:
            try:
                if client is not None:
                    client.service_info_updater.stop()
                    # SDK shutdown 假定 rpc_client 已建好，部分启动时需跳过。
                    if client.grpc_client_proxy.rpc_client is not None:
                        await client.shutdown()
            finally:
                tasks, self._sdk_tasks = self._sdk_tasks, set()
                for task in tasks:
                    task.cancel()
                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)
                for handler in self._sdk_handlers:
                    self._sdk_logger.removeHandler(handler)
                    handler.close()
                self._sdk_handlers = []
