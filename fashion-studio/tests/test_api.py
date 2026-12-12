from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient

from api import app
from comfy_client import QueueError
from graph import workflow


class ApiTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)

    @patch("api.queue")
    async def test_preview_matches_cli(self, queue):
        response = await self.client.post("/preview", json={"seed": 21})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            workflow("shoe.png", "sd_xl_base_1.0.safetensors", "rain", 21),
        )
        queue.assert_not_called()

    async def test_reject_invalid_briefs(self):
        for payload in [
            {"image": "../input.png"},
            {"image": "a.jpg"},
            {"seed": True},
            {"seed": -1},
            {"scene": "unknown"},
            {"url": "override"},
        ]:
            with self.subTest(payload=payload):
                self.assertEqual(
                    (await self.client.post("/preview", json=payload)).status_code, 422
                )

    @patch.dict("os.environ", {"STUDIO_ENABLE_QUEUE": "0"})
    @patch("api.queue")
    async def test_preview_only_by_default(self, queue):
        self.assertEqual((await self.client.post("/jobs", json={})).status_code, 403)
        queue.assert_not_called()

    @patch.dict("os.environ", {"STUDIO_ENABLE_QUEUE": "1"})
    @patch("api.queue", return_value="sample-id")
    async def test_acceptance(self, queue):
        response = await self.client.post("/jobs", json={})
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json(), {"prompt_id": "sample-id"})
        queue.assert_called_once()

    @patch.dict("os.environ", {"STUDIO_ENABLE_QUEUE": "1"})
    @patch("api.queue", side_effect=QueueError("Unavailable"))
    async def test_failed_submission(self, queue):
        self.assertEqual((await self.client.post("/jobs", json={})).status_code, 502)

    @patch.dict("os.environ", {"STUDIO_ENABLE_QUEUE": "1"})
    @patch("api.queue")
    async def test_busy_leaves_preview_available(self, queue):
        from comfy_client import QueueBusy

        queue.side_effect = QueueBusy("busy")
        response = await self.client.post("/jobs", json={})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["retry-after"], "30")
        self.assertEqual((await self.client.post("/preview", json={})).status_code, 200)
        queue.assert_called_once()

    @patch.dict("os.environ", {"STUDIO_ENABLE_QUEUE": "1"})
    @patch("api.job_status", return_value={"state": "failed"})
    async def test_status_route(self, status):
        response = await self.client.get("/jobs/example")
        self.assertEqual(response.json(), {"state": "failed"})
        status.assert_called_once_with("example")
