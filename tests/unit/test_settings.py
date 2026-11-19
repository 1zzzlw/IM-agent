import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from app.bootstrap.settings import load_settings


class SettingsTests(unittest.TestCase):
    def test_environment_overrides_dotenv_and_legacy_keys_still_load(self):
        text = (
            "APP__PORT=9000\nDATABASE__PASSWORD=test-secret\n"
            "DATABASE__MAX_CONNECTIONS=8\nNACOS__GROUP_NAME=IM_GROUP\n"
            "REDIS_MAX_CONNECTIONS=7\nREDIS_SOCKET_TIMEOUT=3\n"
            "MODELS__DIALOGUE__API_KEY=old-secret\n"
        )
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"APP__PORT": "9091"}, clear=True):
            path = Path(directory) / ".env"
            path.write_text(text, encoding="utf-8")
            settings = load_settings(path)
        self.assertEqual(settings.app.port, 9091)
        self.assertEqual(settings.nacos.register_port, 9091)
        self.assertEqual(settings.nacos.group_name, "IM_GROUP")
        self.assertEqual(settings.redis.max_connections, 7)
        self.assertEqual(settings.redis.socket_timeout, 3)
        self.assertNotIn("test-secret", repr(settings))
        self.assertNotIn("old-secret", settings.model_dump_json())
        self.assertNotIn("test-secret", settings.model_dump_json())

    def test_new_redis_keys_override_legacy_and_port_mapping_is_preserved(self):
        values = {"REDIS_MAX_CONNECTIONS": "3", "REDIS__MAX_CONNECTIONS": "9",
                  "NACOS__REGISTER_PORT": "80", "APP__PORT": "9090"}
        with patch.dict(os.environ, values, clear=True):
            settings = load_settings(None)
        self.assertEqual(settings.redis.max_connections, 9)
        self.assertEqual(settings.nacos.register_port, 80)

    def test_invalid_enabled_dependency_configuration_is_rejected(self):
        for values in ({"APP__PORT": "0"}, {"NACOS__REGISTER_IP": "0.0.0.0"},
                       {"DATABASE__MIN_CACHED": "10", "DATABASE__MAX_CACHED": "5"}):
            with self.subTest(values=values), patch.dict(os.environ, values, clear=True):
                with self.assertRaises(ValidationError):
                    load_settings(None)
