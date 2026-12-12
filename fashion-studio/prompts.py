"""Load versioned creative presets without accepting raw prompts over HTTP."""

import json
import os
from pathlib import Path

CONFIG = json.loads(
    Path(
        os.getenv("STUDIO_CONFIG", str(Path(__file__).with_name("config.json")))
    ).read_text(encoding="utf-8")
)
SCENES = CONFIG["scenes"]
SUBJECTS = CONFIG["subjects"]


def conditioning(scene: str, subject: str) -> tuple[str, str]:
    if scene not in SCENES or subject not in SUBJECTS:
        raise ValueError("Unknown scene or subject preset")
    return (
        f"{SUBJECTS[subject]} {SCENES[scene]}",
        f"extra {subject}, {CONFIG['negative']}",
    )
