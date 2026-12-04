"""Host contract checks run inside the pinned Cognee backend image."""

import os
import unittest
from importlib.metadata import packages_distributions
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4


@unittest.skipUnless("cognee" in packages_distributions(), "requires the Cognee host")
class HostConnection(unittest.TestCase):
    def setUp(self):
        from cognee.modules.users.methods import get_authenticated_user
        from cognee_yuque_connector.host import install
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        app = FastAPI()
        install(app)
        self.user = SimpleNamespace(id=uuid4())
        app.dependency_overrides[get_authenticated_user] = lambda: self.user
        self.api = TestClient(app)

    def test_only_configured_owner_can_attach_server_cli(self):
        with patch.dict(os.environ, {"YUQUE_COGNEE_OWNER_ID": str(uuid4())}):
            response = self.api.post("/api/v1/integrations/yuque/connect")
        self.assertEqual(response.status_code, 403)

    def test_invalid_owner_setting_has_actionable_status(self):
        with patch.dict(os.environ, {"YUQUE_COGNEE_OWNER_ID": "malformed"}):
            response = self.api.post("/api/v1/integrations/yuque/connect")
        self.assertEqual(response.status_code, 503)
        self.assertIn("Cognee user UUID", response.json()["detail"])
