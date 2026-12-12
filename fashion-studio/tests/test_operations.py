"""Verify degraded operation and adapter identity without a GPU."""

import hashlib
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from urllib.error import HTTPError

from comfy_client import QueueBusy, QueueError, job_status, queue
from graph import workflow
from prompts import CONFIG


def graph(subject="shoe"):
    return workflow(subject + ".png", CONFIG["checkpoint"], "rain", 42, subject)


class WorkerTests(TestCase):
    def test_subject_controls_conditioning(self):
        jacket = graph("jacket")
        self.assertIn("jacket", jacket["3"]["inputs"]["text"])
        self.assertNotIn("shoe", jacket["4"]["inputs"]["text"])
        self.assertEqual(jacket["8"], graph()["8"])

    @patch("comfy_client.urlopen")
    def test_busy_worker_never_replays_submission(self, send):
        for code in [429, 503]:
            send.reset_mock()
            send.side_effect = HTTPError("http://localhost", code, "busy", {}, None)
            with self.assertRaises(QueueBusy):
                queue(graph())
            send.assert_called_once()

    @patch("comfy_client._request")
    def test_history_requires_saved_output(self, request):
        for entry, state in [
            (None, "unknown_or_pending"),
            ({"status": {"status_str": "error"}}, "failed"),
            (
                {"status": {"status_str": "success", "completed": True}},
                "unknown_or_pending",
            ),
            (
                {
                    "status": {"status_str": "success", "completed": True},
                    "outputs": {"9": {"images": [{"filename": "preview.png"}]}},
                },
                "awaiting_review",
            ),
        ]:
            request.return_value = {"sample": entry}
            self.assertEqual(job_status("sample")["state"], state)

    @patch("comfy_client._request")
    def test_adapter_identity_and_routing(self, request):
        adapter = {
            "file": "test.safetensors",
            "version": "1.0.0",
            "sha256": hashlib.sha256(b"fixture").hexdigest(),
            "strength_model": 0.6,
            "strength_clip": 0.8,
        }
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.dict(CONFIG, lora=adapter),
            patch.dict("os.environ", STUDIO_LORA_DIR=directory),
        ):
            path = Path(directory) / adapter["file"]
            path.write_bytes(b"changed")
            configured = graph()
            self.assertEqual(configured["3"]["inputs"]["clip"], ["10", 1])
            self.assertEqual(configured["6"]["inputs"]["model"], ["10", 0])
            with self.assertRaises(QueueError):
                queue(configured)
            request.assert_not_called()
            path.write_bytes(b"fixture")
            request.return_value = {"prompt_id": "ok"}
            self.assertEqual(queue(configured), "ok")

    def test_invalid_status_id(self):
        with self.assertRaises(ValueError):
            job_status("../private")
