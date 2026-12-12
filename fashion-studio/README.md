# Fashion Studio · Change the scene, keep the product

A designer needs to try a wet street and a studio backdrop without redrawing the sneaker. This independent example turns a short creative brief into a masked ComfyUI workflow. Reviewers can inspect the exact graph through FastAPI before committing GPU time.

![Ivory and green sneaker in a studio and on a wet street](concept.jpg)

*Creative direction only. This AI concept board was generated separately. It is not a render from the workflow below.*

[Open the editor workflow](workflow.json) · [Inspect the API graph](rain.json) · [Run locally](#run-locally) · [See tests](tests/)

## Engineering Challenges Solved

| Creative or operational need | Implementation |
| --- | --- |
| Change a garment or setting without editing the graph | [Versioned presets](config.json) separate subjects, scenes and sampling settings. The CLI and API use the same [prompt builder](prompts.py). |
| Avoid redrawing product details | The source alpha mask drives inpainting and final compositing. The graph routes the original pixels to the opaque region. Fine edges and shadows still need visual review. |
| Protect the queue during an outage | Preview works independently of the worker. A busy response preserves the original asset and allows the editor to keep refining the brief. The client never automatically repeats a POST. |
| Reproduce a review | Save the preset revision, input and model hashes, graph JSON, seed and runtime versions with each review. Tests compare the default export with a checked-in graph. |
| Keep publishing under editorial control | A successful job with a saved output enters `awaiting_review`. The example ends there. A private CMS integration and automatic publishing are outside its scope. |

## ComfyUI workflow

![ComfyUI editor showing the checkpoint, product mask, prompt encoders, sampler, decoder and final composite](workflow.png)

*Captured in ComfyUI 0.48.0 with frontend 1.61.17 on CPU. The two red outlines mark local assets the reviewer must supply, a model checkpoint and a transparent product PNG.*

The [graph builder](graph.py) connects nine nodes. The two CLIP encoders condition the sampler. A separate branch encodes the image for inpainting. After decoding, the compositor uses the original alpha mask to combine the new background and the product. The sampler may change the region around the silhouette, but only the original mask determines which pixels reach the output.

## Run locally

From the repository root, use Python 3.12 in a fresh virtual environment. These first commands require only the standard library.

```sh
cd fashion-studio
python studio.py --scene rain --seed 42 > preview.json
python studio.py --subject jacket --scene studio --seed 42 > jacket.json
python -m unittest test_studio -v
```

Install the pinned API dependencies for the full suite and interactive preview.

```sh
python -m pip install -r requirements.txt
python -m unittest discover -v
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Open [the local API explorer](http://127.0.0.1:8000/docs). Send `{"subject":"shoe","scene":"rain","seed":42}` to **POST /preview**. It returns [rain.json](rain.json) without loading a model.

| Interface | Responsibility |
| --- | --- |
| [CLI](studio.py) and [FastAPI](api.py) | Accept a brief, validate the selected preset and export a graph. |
| [Worker client](comfy_client.py) | Check optional adapter identity, submit one job and interpret worker history. |
| **POST /jobs** | Return 202 with the prompt ID on acceptance. Disabled until `STUDIO_ENABLE_QUEUE=1` is set before server startup. |
| **GET /jobs/{prompt_id}** | Report `unknown_or_pending`, `failed` or `awaiting_review`. No raw worker logs are exposed. |

### Render with your own assets

1. Start ComfyUI on port 8188. For the tested editor version use [this revision](https://github.com/Comfy-Org/ComfyUI/commit/35415aed11de69d5aee991790e29648e3dabfacd). Install a compatible SDXL checkpoint in the worker's checkpoint directory.
2. Add an RGBA cutout named `shoe.png` to its input directory. Use dimensions divisible by eight, for example 1024 × 1024. Keep the product opaque and the editable background transparent. The JPG above has no alpha mask.
3. Drag [workflow.json](workflow.json) into the editor and select the two assets. Alternatively, use the CLI command below with your actual checkpoint filename.

```sh
python studio.py --image shoe.png --checkpoint sd_xl_base_1.0.safetensors --submit
```

The CLI prints the queue ID. Check `output/fashion_review/` on the worker. Inspect the silhouette, stitching, tread, color and contact shadow at full resolution. Reject any visible halos or altered details before publishing.

### Model and LoRA versions

The default graph needs no LoRA. To add one, copy [config.json](config.json) to a local file and point `STUDIO_CONFIG` at that file. Increment the revision, specify the compatible base checkpoint and replace the null `lora` field with an object containing these keys.

| Key | Value |
| --- | --- |
| `file` | A versioned filename such as `linen-v2.safetensors` |
| `version` | Adapter release, for example `2.0.0` |
| `sha256` | Actual lowercase SHA-256 digest of the adapter file |
| `strength_model`, `strength_clip` | Numeric weights for the model and text encoder |

Set `STUDIO_LORA_DIR` to the same read-only adapter directory used by the worker. Restart the API after changing configuration. The client checks the file digest before submission and rejects an alternate checkpoint name when the adapter is active. Base checkpoint bytes are not verified automatically. The editor export is the default graph. Generate fresh API JSON after changing presets.

## Deployment

The [Dockerfile](Dockerfile) packages the API only. The worker runs separately. Bind the preview service to localhost.

```sh
docker build -t fashion-studio .
docker run --rm -p 127.0.0.1:8000:8000 fashion-studio
```

For a private worker, configure `COMFY_URL` with the worker's reachable internal URL and enable submission explicitly. Container localhost refers to the API container. The example has no authentication layer and should stay on a trusted network.

```mermaid
flowchart TD
  A[Creative brief] --> B[FastAPI]
  B --> C[Graph preview]
  B --> D[ComfyUI worker]
  D --> E[Local review folder]
  E --> F[Editor review]
  F -. Approved asset .-> G[Optional S3 storage]
  G -. Private integration .-> H[Editorial CMS]
```

Solid lines show the example workflow. Dashed lines describe a possible AWS extension. S3 upload and CMS publication are not implemented.

### Failure handling

- **Busy worker** — HTTP 429 or 503 from ComfyUI becomes 503 with a 30-second retry hint. Continue using preview and check the queue before submitting again.
- **Timeout or invalid acknowledgement** — the API returns 502. Check worker history first because the original request might have been accepted.
- **Inference failure** — a recorded execution error yields `failed`. Retain the original product image. Inspect memory, input assets and model compatibility before rerunning.
- **Missing history** — a missing record is inconclusive. The API does not report it as a completed render.

## Verification

[Graph tests](test_studio.py) compare the exported editor connections and frozen API graph. [API tests](tests/test_api.py) check preview parity, invalid inputs and queue controls. [Worker tests](tests/test_operations.py) cover adapter checksums, busy responses and output state.

The editor loaded all nine nodes and fifteen connections. Live server validation identified the two missing input assets. Queue success, overload and inference failures are covered with simulated responses. A GPU render, visual quality acceptance and Docker build remain unverified.
