"""Local review API. Submission is disabled unless explicitly enabled."""

import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from comfy_client import QueueBusy, QueueError, job_status, queue
from graph import workflow
from prompts import CONFIG

app = FastAPI(title="Fashion Studio", version="1.0")


class Brief(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    subject: str = "shoe"
    image: str | None = None
    checkpoint: str = CONFIG["checkpoint"]
    scene: str = "rain"
    seed: int = Field(default=42, ge=0, lt=2**64)


@app.post("/preview")
def preview(brief: Brief) -> dict:
    """Build a graph for review without contacting ComfyUI."""
    try:
        return workflow(
            image=brief.image if brief.image is not None else brief.subject + ".png",
            **brief.model_dump(exclude={"image"}),
        )
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@app.post("/jobs", status_code=202)
def submit(brief: Brief) -> dict[str, str]:
    """Request one render and return its queue identifier."""
    if os.getenv("STUDIO_ENABLE_QUEUE") != "1":
        raise HTTPException(403, "Queue disabled. Review /preview first.")
    graph = preview(brief)
    try:
        return {"prompt_id": queue(graph)}
    except QueueBusy as error:
        raise HTTPException(503, str(error), headers={"Retry-After": "30"}) from error
    except QueueError as error:
        raise HTTPException(502, str(error)) from error


@app.get("/jobs/{prompt_id}")
def status(prompt_id: str) -> dict:
    """Report only the state of the requested job, never raw server history."""
    if os.getenv("STUDIO_ENABLE_QUEUE") != "1":
        raise HTTPException(403, "Queue disabled.")
    try:
        return job_status(prompt_id)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    except QueueError as error:
        raise HTTPException(502, str(error)) from error
