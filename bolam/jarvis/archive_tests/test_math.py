"""Test the CPU paths on tiny deterministic arrays, never downloaded weights."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from ai_archive import catalog, numpy_models as nm, policy, worker


class TensorTests(unittest.TestCase):
    def test_checked_views_have_exact_shape_and_no_copy(self):
        header = {"x": {"dtype": "F32", "shape": [1, 2], "data_offsets": [0, 8]}}
        values = np.array([3.5, -0.5], dtype="<f4").tobytes()

        def blob():
            h = json.dumps(header).encode()
            return len(h).to_bytes(8, "little") + h + values

        view = nm._weights(blob())["x"]
        np.testing.assert_array_equal(view, [[3.5, -0.5]])
        self.assertFalse(view.flags.owndata)
        self.assertFalse(view.flags.writeable)
        for field, invalid in (("dtype", "I32"), ("shape", [1, 3]), ("data_offsets", [1, 9])):
            with patch.dict(header["x"], {field: invalid}), self.assertRaises(catalog.Blocked):
                nm._weights(blob())

    def test_decoder_is_causal_and_encoder_is_bidirectional(self):
        table = np.arange(32, dtype=np.float32).reshape(32, 1)
        decoder = nm._bias(table, 5, True)[0]
        np.testing.assert_array_equal(decoder[-1], [4, 3, 2, 1, 0])
        self.assertTrue(np.isneginf(decoder[0, 1:]).all())
        encoder = nm._bias(table, 5, False)[0]
        np.testing.assert_array_equal(encoder[2], [2, 1, 0, 17, 18])
        self.assertTrue(np.isfinite(nm._bias(table, 64, False)).all())

    def test_rms_normalization(self):
        result = nm._norm(np.array([[3.0, 4.0]]), np.array([2.0, 1.0]))
        np.testing.assert_allclose(result[0], np.array([6, 4])/np.sqrt(12.5 + 1e-6))

    def test_output_limit_and_early_eos(self):
        tokenizer = Mock()
        tokenizer.encode.return_value.ids = [2, 3]
        tokenizer.decode.return_value = "printed"
        weights = {"lm_head.weight": np.eye(3)}
        with (patch.object(nm, "_weights", return_value=weights),
              patch.object(nm, "_stack", return_value=np.array([[0, 0, 1]])) as stack):
            result = nm.generate(b"test", tokenizer, "prompt")
            self.assertEqual((result["tokens"], result["truncated"]), (24, True))
            self.assertEqual(stack.call_args_list[0].args[1], [2, 3, 1])
        with (patch.object(nm, "_weights", return_value=weights),
              patch.object(nm, "_stack", side_effect=[np.eye(3), np.eye(3), np.eye(3)[:2]])):
            result = nm.generate(b"test", tokenizer, "prompt")
            self.assertEqual((result["tokens"], result["truncated"]), (1, False))
        tokenizer.encode.return_value.ids = [1] * 64
        with self.assertRaises(catalog.Blocked):
            nm.generate(b"test", tokenizer, "prompt")

    def test_cls_pooling_ignores_masked_positions(self):
        # Identity projections and synthetic opposing token embeddings.
        base = np.linspace(-1, 1, 384, dtype=np.float32)
        identity = np.eye(384, dtype=np.float32)
        zero = np.zeros_like(base)
        weights = {
            "embeddings.word_embeddings.weight": np.stack([base, -base]),
            "embeddings.token_type_embeddings.weight": np.zeros((1, 384), dtype=np.float32),
            "embeddings.position_embeddings.weight": np.zeros((2, 384), dtype=np.float32),
            "embeddings.LayerNorm.weight": np.ones_like(base),
            "embeddings.LayerNorm.bias": zero,
        }
        for i in range(12):
            prefix = f"encoder.layer.{i}."
            for k in ("attention.self.key", "attention.self.query", "attention.self.value",
                      "attention.output.dense", "intermediate.dense", "output.dense"):
                weights[prefix + k + ".weight"] = identity
                weights[prefix + k + ".bias"] = zero
            for k in ("attention.output.LayerNorm", "output.LayerNorm"):
                weights[prefix + k + ".weight"] = np.ones_like(base)
                weights[prefix + k + ".bias"] = zero
        with patch.object(nm, "_weights", return_value=weights):
            encode = nm.bge_encoder(b"test")
        result = encode(np.array([[0, 1], [0, 0], [1, 0]]), np.array([[1, 0]]*3))
        self.assertEqual(result.shape, (3, 384))
        np.testing.assert_allclose(result[0], result[1])
        self.assertFalse(np.allclose(result[0], result[2]))
        self.assertTrue(np.isfinite(result).all())

    def test_retrieval_compares_only_present_priority_names(self):
        def skill(name, priority=True, present=True):
            return catalog.Skill(name, "domain", "unused", "not read", "0"*64,
                                 "not used", priority, present)

        candidates = [skill("cat"), skill("dog"), skill("missing", present=False),
                      skill("unreviewed", priority=False)]
        codec = Mock()
        calls = []

        def encode(texts):
            calls.extend(texts)
            return [SimpleNamespace(ids=[int("dog" in s)], attention_mask=[1]) for s in texts]

        codec.encode_batch.side_effect = encode
        with patch.object(worker, "mini_encoder", return_value=lambda ids, mask: np.eye(2)[ids[:, 0]]):
            res = worker.rank(policy.MINI, b"fixture", codec, "dog", candidates)
        self.assertEqual(res["compared"], 2)
        self.assertEqual(res["ranked"][0]["skill"], "dog")
        self.assertEqual(res["ranked"][0]["cosine"], 1.0)
        self.assertEqual(calls, ["dog", "cat domain", "dog domain"])
        with self.assertRaises(catalog.Blocked):
            worker.rank(policy.MINI, b"fixture", codec, "test", [])
