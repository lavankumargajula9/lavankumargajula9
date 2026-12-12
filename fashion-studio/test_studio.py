import json
import unittest
from pathlib import Path
from unittest.mock import patch

import comfy_client
from graph import workflow


def example(scene="rain", seed=42):
    return workflow("shoe.png", "model.safetensors", scene, seed)


class StudioTests(unittest.TestCase):
    def test_graph(self):
        graph = example()
        for key, node in graph.items():
            for value in node["inputs"].values():
                if isinstance(value, list):
                    self.assertIn(value[0], graph)
                    self.assertLess(int(value[0]), int(key))
        self.assertEqual(graph["9"]["inputs"]["images"], ["8", 0])

    def test_original_pixels_outside_mask(self):
        graph = example()
        composite = graph["8"]["inputs"]
        self.assertEqual(composite["destination"], ["2", 0])
        self.assertEqual(composite["source"], ["7", 0])
        self.assertEqual(composite["mask"], ["2", 1])
        self.assertEqual(graph["5"]["inputs"]["mask"], composite["mask"])

    def test_repeatable(self):
        self.assertEqual(example(), example())
        self.assertNotEqual(example()["3"], example("studio")["3"])
        self.assertEqual(example(seed=9)["6"]["inputs"]["seed"], 9)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            example(seed=-1)
        with self.assertRaises(ValueError):
            workflow("../shoe.png", "model.safetensors", "rain", 0)

    @patch("comfy_client.urlopen")
    def test_submit(self, send):
        response = send.return_value.__enter__.return_value
        response.read.return_value = b'{"prompt_id":"sample"}'
        self.assertEqual(comfy_client.queue(example()), "sample")
        self.assertEqual(json.loads(send.call_args.args[0].data), {"prompt": example()})
        response.read.return_value = b'{"node_errors":{"1":"invalid model"}}'
        with self.assertRaises(comfy_client.QueueError):
            comfy_client.queue(example())

    def test_export_matches_reviewed_graph(self):
        expected = json.loads(Path(__file__).with_name("rain.json").read_text())
        self.assertEqual(
            workflow("shoe.png", "sd_xl_base_1.0.safetensors", "rain", 42), expected
        )

    def test_scene_change_preserves_sampling_and_mask(self):
        rain, studio = example(), example("studio")
        self.assertEqual({key for key in rain if rain[key] != studio[key]}, {"3", "9"})

    @patch("comfy_client.urlopen", side_effect=TimeoutError)
    def test_timeout_does_not_duplicate_job(self, send):
        with self.assertRaises(comfy_client.QueueError):
            comfy_client.queue(example())
        send.assert_called_once()

    def test_editor_export_matches_api_connections(self):
        ui = json.loads(Path(__file__).with_name("workflow.json").read_text())
        graph = workflow("shoe.png", "sd_xl_base_1.0.safetensors", "rain", 42)
        nodes = {str(node["id"]): node for node in ui["nodes"]}
        self.assertEqual(
            {key: node["type"] for key, node in nodes.items()},
            {key: node["class_type"] for key, node in graph.items()},
        )
        connections = {}
        for _, source, output, destination, slot, _ in ui["links"]:
            name = nodes[str(destination)]["inputs"][slot]["name"]
            connections[str(destination), name] = [str(source), output]
        expected = {
            (key, name): value
            for key, node in graph.items()
            for name, value in node["inputs"].items()
            if isinstance(value, list)
        }
        self.assertEqual(connections, expected)
