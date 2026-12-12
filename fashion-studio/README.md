# Fashion Studio · One sneaker, two settings

![Creative direction showing an ivory and green sneaker in a studio and on rain-soaked pavement](concept.jpg)

*AI-generated concept board created separately to illustrate the brief. The images above are not output from this ComfyUI workflow.*

## The brief

Place the same sneaker on wet pavement at dusk while keeping the suede panels, heel tab and outsole intact. A designer should be able to try a second setting without having to recreate the product.

[Python workflow builder](studio.py) · [ComfyUI API graph](rain.json) · [Regression tests](test_studio.py)

## How the edit works

The input is a cutout PNG. Opaque pixels mark the product and transparent pixels mark the editable background. The workflow uses the alpha mask twice. It first directs diffusion to the background, then composites the generated scene over the original using the same mask. This second pass keeps the original opaque shoe pixels even if the model redraws part of the upper. Semi-transparent edges blend with the new setting.

| Stage | What to inspect |
| --- | --- |
| Input | Check that the cutout retains the laces and tread. Remove the old background shadow. |
| Generation | Compare the studio and rain presets at the same seed. Look for duplicated shoes and implausible reflections. |
| Editorial review | Check the edge at 100% zoom, grounding, light direction and product color. Reject visible halos and floating soles. |

## Run the offline checks

From this directory with Python 3.11 or newer, run the tests and export a graph. No model or API key is needed for these steps.

```sh
python -m unittest -v
python studio.py --scene studio --seed 42 > studio.json
```

## Render with local ComfyUI

1. Start ComfyUI locally on port 8188. Place a compatible SDXL base checkpoint in its checkpoints directory.
2. Put your own transparent RGBA cutout named `shoe.png` in the ComfyUI input directory. Use dimensions divisible by eight, such as 1024 × 1024. The concept JPG lacks the alpha mask needed for this step.
3. Pass the actual checkpoint filename. The command below submits one job through the [ComfyUI API](https://docs.comfy.org/development/comfyui-server/comms_routes).

```sh
python studio.py --scene rain --seed 42 --checkpoint sd_xl_base_1.0.safetensors --submit
```

The CLI prints the queue ID. Check ComfyUI for completion and inspect the saved image under `output/fashion_review/`. Nothing is published automatically.

## Verification

Five offline tests cover graph links, mask routing, repeatability, input validation and mocked API submission. A live GPU render and visual acceptance test are still pending. This independent example contains no client assets, CMS credentials or employer code.
