"""Submit once. A lost acknowledgement does not mean the GPU job was cancelled."""

import hashlib
import json
import os
import re
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from prompts import CONFIG

BASE = os.getenv("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")


class QueueError(RuntimeError):
    """An ambiguous request or a malformed server response."""


class QueueBusy(QueueError):
    """The worker reported overload."""


def verify_adapter() -> None:
    adapter = CONFIG["lora"]
    if adapter is None:
        return
    root = os.getenv("STUDIO_LORA_DIR")
    if not root:
        raise QueueError("Set STUDIO_LORA_DIR to the worker's shared adapter folder.")
    try:
        with (Path(root) / adapter["file"]).open("rb") as source:
            digest = hashlib.file_digest(source, "sha256").hexdigest()
    except OSError as error:
        raise QueueError("Configured adapter unavailable.") from error
    if digest != adapter["sha256"]:
        raise QueueError("Adapter checksum mismatch. Submission stopped.")


def _request(path: str, payload: dict | None = None) -> dict:
    request = Request(
        BASE + path,
        data=None if payload is None else json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=15) as response:
            reply = json.load(response)
    except HTTPError as error:
        if error.code in {429, 503}:
            raise QueueBusy(
                "Worker busy. Keep the preview and check the queue before resubmitting."
            ) from error
        raise QueueError(
            f"ComfyUI returned HTTP {error.code}. Check inputs and job history."
        ) from error
    except (URLError, OSError, ValueError) as error:
        raise QueueError(
            "ComfyUI unavailable. Check job history before retrying."
        ) from error
    if not isinstance(reply, dict):
        raise QueueError("Unexpected ComfyUI response.")
    return reply


def queue(graph: dict) -> str:
    verify_adapter()
    reply = _request("/prompt", {"prompt": graph})
    prompt_id = reply.get("prompt_id")
    if (
        reply.get("node_errors")
        or not isinstance(prompt_id, str)
        or not prompt_id.strip()
    ):
        raise QueueError(
            "ComfyUI did not confirm a job. Check the checkpoint and input file."
        )
    return prompt_id


def job_status(prompt_id: str) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", prompt_id):
        raise ValueError("Invalid queue identifier")
    entry = _request("/history/" + prompt_id).get(prompt_id)
    if entry is None:
        return {"state": "unknown_or_pending"}
    if not isinstance(entry, dict) or not isinstance(entry.get("status"), dict):
        raise QueueError("Malformed history entry.")
    status = entry["status"]
    if status.get("status_str") == "error":
        return {
            "state": "failed",
            "action": "Retain the original image and inspect worker logs.",
        }
    outputs = entry.get("outputs", {})
    output = outputs.get("9") if isinstance(outputs, dict) else None
    if (
        status.get("completed")
        and status.get("status_str") == "success"
        and isinstance(output, dict)
        and output.get("images")
    ):
        # Private CMS integration is outside this demo. An editor must approve the image.
        return {"state": "awaiting_review"}
    return {"state": "unknown_or_pending"}
