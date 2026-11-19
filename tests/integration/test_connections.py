import asyncio
import logging
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from imagent.adapters.config import MySQLConfig, NacosConfig, RedisConfig
from imagent.adapters.database.mysql import MySQLConnection
from imagent.adapters.nacos import NacosRegistration
from imagent.adapters.redis import RedisConnection
from imagent.contracts import DependencyUnavailable


class ConnectionTests(unittest.IsolatedAsyncioTestCase):
    async def test_mysql_select_transaction_rollback_and_close(self):
        cursor = Mock()
        cursor.fetchone.return_value = {"ok": 1}
        db = Mock()
        db.cursor.return_value.__enter__ = Mock(return_value=cursor)
        db.cursor.return_value.__exit__ = Mock(return_value=False)
        pool = Mock()
        pool.connection.return_value = db
        adapter = MySQLConnection(MySQLConfig())
        with patch("dbutils.pooled_db.PooledDB", return_value=pool) as factory:
            await adapter.start()
        self.assertEqual(factory.call_args.kwargs["setsession"], ["SET time_zone = '+08:00'"])
        cursor.execute.assert_called_once_with("SELECT 1 AS ok")
        db.commit.assert_called_once()
        with self.assertRaisesRegex(ValueError, "rollback"):
            with adapter.transaction():
                raise ValueError("rollback")
        db.rollback.assert_called_once()
        self.assertEqual(db.close.call_count, 2)
        await adapter.close()
        await adapter.close()
        pool.close.assert_called_once()

    async def test_mysql_failed_start_closes_pool(self):
        adapter = MySQLConnection(MySQLConfig())
        pool = Mock()
        with patch.object(adapter, "_create_pool", return_value=pool), patch.object(
            adapter, "ping", new=AsyncMock(side_effect=OSError("offline"))
        ):
            with self.assertRaises(OSError):
                await adapter.start()
        pool.close.assert_called_once()
        self.assertIsNone(adapter._pool)

    async def test_redis_failed_start_releases_owned_client(self):
        client = SimpleNamespace(ping=AsyncMock(side_effect=OSError("offline")), aclose=AsyncMock())
        adapter = RedisConnection(RedisConfig())
        with patch("redis.asyncio.Redis", return_value=client):
            with self.assertRaises(OSError):
                await adapter.start()
        client.aclose.assert_awaited_once()
        await adapter.close()
        client.aclose.assert_awaited_once()

    def naming_client(self):
        return SimpleNamespace(
            grpc_client_proxy=SimpleNamespace(start=AsyncMock(), rpc_client=object()),
            service_info_updater=SimpleNamespace(stop=Mock()),
            register_instance=AsyncMock(return_value=True),
            deregister_instance=AsyncMock(return_value=True),
            server_health=AsyncMock(return_value=True), shutdown=AsyncMock(),
        )

    async def test_nacos_register_and_deregister_use_same_identity(self):
        client = self.naming_client()
        with tempfile.TemporaryDirectory() as directory:
            adapter = NacosRegistration(NacosConfig(register_port=9090), Path(directory))
            with patch("v2.nacos.NacosNamingService", return_value=client):
                await adapter.start()
            self.assertTrue(await adapter.ping())
            await adapter.close()
            await adapter.close()
        registered = client.register_instance.call_args.args[0]
        removed = client.deregister_instance.call_args.args[0]
        for field in ("service_name", "group_name", "ip", "port", "cluster_name", "ephemeral"):
            self.assertEqual(getattr(registered, field), getattr(removed, field))
        client.shutdown.assert_awaited_once()
        self.assertFalse(await adapter.ping())

    async def test_nacos_rejection_and_partial_connection_are_cleaned(self):
        for partial in (False, True):
            with self.subTest(partial=partial), tempfile.TemporaryDirectory() as directory:
                client = self.naming_client()
                if partial:
                    client.grpc_client_proxy.rpc_client = None
                    client.grpc_client_proxy.start.side_effect = TimeoutError("offline")
                else:
                    client.register_instance.return_value = False
                adapter = NacosRegistration(NacosConfig(register_port=9090), Path(directory))
                with patch("v2.nacos.NacosNamingService", return_value=client):
                    with self.assertRaises((TimeoutError, DependencyUnavailable)):
                        await adapter.start()
                self.assertIsNone(adapter.client)
                client.service_info_updater.stop.assert_called()
                if not partial:
                    client.shutdown.assert_awaited_once()

    async def test_nacos_shutdown_still_runs_when_deregister_fails(self):
        client = self.naming_client()
        client.deregister_instance.side_effect = OSError("offline")
        with tempfile.TemporaryDirectory() as directory:
            adapter = NacosRegistration(NacosConfig(register_port=9090), Path(directory))
            with patch("v2.nacos.NacosNamingService", return_value=client):
                await adapter.start()
            with self.assertRaises(OSError):
                await adapter.close()
        client.shutdown.assert_awaited_once()

    async def test_real_sdk_constructor_tasks_and_log_handlers_are_released(self):
        # 使用真实 SDK 的构造器，但替换连接步骤，不向 Nacos 发出任何请求。
        from v2.nacos.common.constants import Constants

        logger = logging.getLogger(Constants.NAMING_MODULE)
        handlers_before = set(logger.handlers)
        tasks_before = asyncio.all_tasks()
        with tempfile.TemporaryDirectory() as directory:
            adapter = NacosRegistration(NacosConfig(register_port=9090), Path(directory))
            with patch(
                "v2.nacos.naming.remote.naming_grpc_client_proxy.NamingGRPCClientProxy.start",
                new=AsyncMock(side_effect=TimeoutError("offline")),
            ):
                with self.assertRaises(TimeoutError):
                    await adapter.start()
            self.assertEqual(set(logger.handlers), handlers_before)
            self.assertFalse(asyncio.all_tasks() - tasks_before)
