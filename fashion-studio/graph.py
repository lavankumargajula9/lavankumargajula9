"""Pure graph assembly, shared by the CLI and HTTP routes."""

import re

from prompts import CONFIG, SCENES, conditioning


def workflow(
    image: str, checkpoint: str, scene: str, seed: int, subject: str = "shoe"
) -> dict:
    """Return a new ComfyUI API graph without touching disk or the queue."""
    if type(seed) is not int or scene not in SCENES or not 0 <= seed < 2**64:
        raise ValueError("Invalid scene or seed")
    for name, suffix in [(image, ".png"), (checkpoint, ".safetensors")]:
        if not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_. -]{1,199}", name
        ) or not name.lower().endswith(suffix):
            raise ValueError("Use a plain PNG or checkpoint filename")

    positive, negative = conditioning(scene, subject)

    def node(kind, **inputs):
        return {"class_type": kind, "inputs": inputs}

    graph = {
        "1": node("CheckpointLoaderSimple", ckpt_name=checkpoint),
        "2": node("LoadImage", image=image),
        "3": node(
            "CLIPTextEncode",
            clip=["1", 1],
            text=positive,
        ),
        "4": node(
            "CLIPTextEncode",
            clip=["1", 1],
            text=negative,
        ),
        "5": node(
            "VAEEncodeForInpaint",
            pixels=["2", 0],
            mask=["2", 1],
            vae=["1", 2],
            grow_mask_by=CONFIG["mask_growth"],
        ),
        "6": node(
            "KSampler",
            model=["1", 0],
            positive=["3", 0],
            negative=["4", 0],
            latent_image=["5", 0],
            seed=seed,
            **CONFIG["sampling"],
        ),
        "7": node("VAEDecode", samples=["6", 0], vae=["1", 2]),
        "8": node(
            "ImageCompositeMasked",
            destination=["2", 0],
            source=["7", 0],
            mask=["2", 1],
            x=0,
            y=0,
            resize_source=False,
        ),
        "9": node(
            "SaveImage",
            images=["8", 0],
            filename_prefix=f"fashion_review/{subject}_{scene}_{seed}",
        ),
    }

    adapter = CONFIG["lora"]
    if adapter is not None:
        if checkpoint != CONFIG["checkpoint"]:
            raise ValueError("Adapter requires its configured base checkpoint")
        if (
            not re.fullmatch(r"[A-Za-z0-9_.-]+[.]safetensors", adapter["file"])
            or not re.fullmatch(r"[0-9a-f]{64}", adapter["sha256"])
            or not adapter["version"]
        ):
            raise ValueError("Adapter requires a version, filename and SHA-256 digest")
        graph["10"] = node(
            "LoraLoader",
            model=["1", 0],
            clip=["1", 1],
            lora_name=adapter["file"],
            strength_model=adapter["strength_model"],
            strength_clip=adapter["strength_clip"],
        )
        graph["6"]["inputs"]["model"] = ["10", 0]
        for encoder in ("3", "4"):
            graph[encoder]["inputs"]["clip"] = ["10", 1]
    return graph
