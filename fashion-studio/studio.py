"""Build a masked background edit and optionally queue it on local ComfyUI."""

import argparse
import json
from urllib.error import URLError
from urllib.request import Request, urlopen

SCENES = {
    "rain": "Wet asphalt at dusk, amber window reflections, shallow depth of field",
    "studio": "Warm grey seamless studio backdrop, diffused daylight, soft contact shadow",
}


def workflow(image, checkpoint, scene, seed):
    if scene not in SCENES or not 0 <= seed < 2**64:
        raise ValueError("Invalid scene or seed")
    for name, suffix in [(image, ".png"), (checkpoint, ".safetensors")]:
        if (
            not name.lower().endswith(suffix)
            or any(c in name for c in ("/", "\\", ":"))
            or name.startswith(".")
        ):
            raise ValueError("Use a plain PNG or checkpoint filename")

    def node(kind, **inputs):
        return {"class_type": kind, "inputs": inputs}

    return {
        "1": node("CheckpointLoaderSimple", ckpt_name=checkpoint),
        "2": node("LoadImage", image=image),
        "3": node(
            "CLIPTextEncode",
            clip=["1", 1],
            text="Editorial photo of one running shoe. " + SCENES[scene],
        ),
        "4": node(
            "CLIPTextEncode",
            clip=["1", 1],
            text="extra shoe, text, watermark, duplicate, floating object",
        ),
        "5": node(
            "VAEEncodeForInpaint",
            pixels=["2", 0],
            mask=["2", 1],
            vae=["1", 2],
            grow_mask_by=4,
        ),
        "6": node(
            "KSampler",
            model=["1", 0],
            positive=["3", 0],
            negative=["4", 0],
            latent_image=["5", 0],
            seed=seed,
            steps=28,
            cfg=6.5,
            sampler_name="euler",
            scheduler="normal",
            denoise=1.0,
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
            filename_prefix=f"fashion_review/{scene}_{seed}",
        ),
    }


def queue(graph):
    req = Request(
        "http://127.0.0.1:8188/prompt",
        data=json.dumps({"prompt": graph}).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urlopen(req, timeout=15) as response:
        reply = json.load(response)
    if not reply.get("prompt_id") or reply.get("node_errors"):
        raise ValueError(f"Check node configuration: {reply}")
    return reply["prompt_id"]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image", default="shoe.png")
    p.add_argument("--checkpoint", default="sd_xl_base_1.0.safetensors")
    p.add_argument("--scene", choices=SCENES, default="rain")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--submit", action="store_true", help="Queue one GPU job on localhost"
    )
    args = p.parse_args()
    try:
        graph = workflow(args.image, args.checkpoint, args.scene, args.seed)
        if args.submit:
            print("Queued for review:", queue(graph))
        else:
            print(json.dumps(graph, indent=2))
    except (ValueError, URLError, TimeoutError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
