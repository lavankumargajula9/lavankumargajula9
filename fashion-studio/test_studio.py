import json
import unittest
from unittest.mock import patch

import studio


def example(scene="rain", seed=42):
    return studio.workflow("shoe.png", "model.safetensors", scene, seed)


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
            studio.workflow("../shoe.png", "model.safetensors", "rain", 0)

    @patch("studio.urlopen")
    def test_submit(self, send):
        response = send.return_value.__enter__.return_value
        response.read.return_value = b'{"prompt_id":"sample"}'
        self.assertEqual(studio.queue(example()), "sample")
        self.assertEqual(json.loads(send.call_args.args[0].data), {"prompt": example()})
        response.read.return_value = b'{"node_errors":{"1":"invalid model"}}'
        with self.assertRaises(ValueError):
            studio.queue(example())
