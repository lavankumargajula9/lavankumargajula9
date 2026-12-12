"""Build a masked background edit and optionally queue it on local ComfyUI."""

import argparse
import json

from comfy_client import QueueError, queue
from graph import workflow
from prompts import CONFIG, SCENES, SUBJECTS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image")
    parser.add_argument("--subject", choices=SUBJECTS, default="shoe")
    parser.add_argument("--checkpoint", default=CONFIG["checkpoint"])
    parser.add_argument("--scene", choices=SCENES, default="rain")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--submit", action="store_true", help="Queue one GPU job on localhost"
    )
    args = parser.parse_args()
    try:
        graph = workflow(
            args.image or args.subject + ".png",
            args.checkpoint,
            args.scene,
            args.seed,
            args.subject,
        )
        if args.submit:
            print("Queued for review:", queue(graph))
        else:
            print(json.dumps(graph, indent=2))
    except (ValueError, QueueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
