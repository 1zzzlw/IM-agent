import unittest
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app.bootstrap.resources import Resources
from app.bootstrap.settings import Settings
from app.server import create_app
from imagent.contracts import DependencyUnavailable


class ResourceTests(unittest.IsolatedAsyncioTestCase):
    async def test_partial_start_closes_in_reverse_order(self):
        events = []

        def connection(name, fail=False):
            async def start():
                events.append(f"start:{name}")
                if fail:
                    raise OSError("secret must not reach HTTP")

            async def close():
                events.append(f"close:{name}")

            return AsyncMock(start=start, close=close)

        resources = Resources({"mysql": connection("mysql"), "redis": connection("redis", True)})
        with self.assertRaises(DependencyUnavailable) as error:
            await resources.start()
        self.assertNotIn("secret", str(error.exception))
        self.assertEqual(events, ["start:mysql", "start:redis", "close:redis", "close:mysql"])
        self.assertEqual((await resources.health())["mysql"], "unavailable")

    async def test_shutdown_continues_after_one_close_fails(self):
        first, second = AsyncMock(), AsyncMock()
        second.close.side_effect = OSError("offline")
        resources = Resources({"mysql": first, "redis": second})
        await resources.start()
        with self.assertRaises(OSError):
            await resources.close()
        first.close.assert_awaited_once()
        second.close.assert_awaited_once()


class HostTests(unittest.TestCase):
    def test_health_changes_when_a_dependency_is_lost(self):
        mysql = AsyncMock()
        mysql.ping.return_value = True
        resources = Resources({"mysql": mysql, "redis": None, "nacos": None})
        app = create_app(Settings(_env_file=None), resources)
        with TestClient(app) as client:
            self.assertEqual(client.get("/health/live").status_code, 200)
            response = client.get("/health/ready")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["dependencies"]["redis"], "disabled")
            self.assertEqual(len(client.get("/api/systems").json()["systems"]), 8)
            mysql.ping.side_effect = OSError("private connection detail")
            response = client.get("/health/ready")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private", response.text)
        mysql.start.assert_awaited_once()
        mysql.close.assert_awaited_once()
