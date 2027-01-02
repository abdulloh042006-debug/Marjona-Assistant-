"""Small CPU kernels for the two exactly pinned F32 safetensors snapshots.

This narrow NumPy path only receives an already verified safetensors buffer.
No pickle, model code, config loader, Torch, download or accelerator provider.
"""
from __future__ import annotations

import json
import math

import numpy as np

from .catalog import require


def _weights(data):
    length = int.from_bytes(data[:8], "little")
    require(0 < length < 65536, "Unsupported tensor header.")
    header = json.loads(data[8:8 + length])
    weights = {}
    for key, record in header.items():
        if key in ("__metadata__", "embeddings.position_ids"):
            continue
        start, end = record["data_offsets"]
        shape = record["shape"]
        require(record["dtype"] == "F32" and end - start == 4 * math.prod(shape)
                and 0 <= start < end <= len(data) - length - 8, "Unsupported tensor.")
        # Views keep only one copy of the verified weights.
        weights[key] = np.frombuffer(data, "<f4", math.prod(shape), 8 + length + start).reshape(shape)
    return weights


def _bias(table, n, decoder):
    """T5 relative position buckets. In the decoder mask all future keys."""
    index = np.arange(n)
    delta = index[None, :] - index[:, None]
    buckets = 32 if decoder else 16
    exact = buckets // 2
    distance = np.abs(delta)
    log = np.log(np.maximum(distance, exact) / exact) / math.log(128 / exact)
    large = np.minimum(buckets - 1, exact + (log * (buckets - exact)).astype(int))
    bucket = np.where(distance < exact, distance, large)
    if not decoder:
        bucket += (delta > 0) * buckets
    bias = table[bucket].transpose(2, 0, 1)
    if decoder:
        bias[:, delta > 0] = -np.inf
    return bias


def _norm(x, scale):
    return x * (1.0 / np.sqrt((x * x).mean(axis=1, keepdims=True) + 1e-6)) * scale


def _attention(weights, prefix, x, memory=None, bias=None):
    query = _norm(x, weights[prefix + "layer_norm.weight"])
    source = query if memory is None else memory
    prefix += "SelfAttention." if memory is None else "EncDecAttention."

    def project(rows, key):
        return (rows @ weights[prefix + key + ".weight"].T).reshape(-1, 6, 64).transpose(1, 0, 2)

    # T5 folds head scaling into its learned projections.
    logits = project(query, "q") @ project(source, "k").transpose(0, 2, 1)
    if bias is not None:
        logits += bias
    prob = np.exp(logits - logits.max(axis=-1, keepdims=True))
    prob /= prob.sum(axis=-1, keepdims=True)
    mix = (prob @ project(source, "v")).transpose(1, 0, 2).reshape(-1, 384)
    return x + mix @ weights[prefix + "o.weight"].T


def _stack(weights, ids, memory=None):
    decoder = memory is not None
    name = "decoder" if decoder else "encoder"
    x = weights["shared.weight"][ids]
    bias = _bias(weights[name + ".block.0.layer.0.SelfAttention.relative_attention_bias.weight"],
                 len(ids), decoder)
    for number in range(8):
        layer = f"{name}.block.{number}.layer."
        x = _attention(weights, layer + "0.", x, bias=bias)
        if decoder:
            x = _attention(weights, layer + "1.", x, memory)
        ff = layer + ("2." if decoder else "1.")
        y = _norm(x, weights[ff + "layer_norm.weight"])
        ff += "DenseReluDense."
        gate = y @ weights[ff + "wi_0.weight"].T
        # The checkpoint's gated-gelu feed-forward uses the tanh approximation.
        gate = 0.5 * gate * (1 + np.tanh(math.sqrt(2 / math.pi) * (gate + 0.044715 * gate**3)))
        x += (gate * (y @ weights[ff + "wi_1.weight"].T)) @ weights[ff + "wo.weight"].T
    return _norm(x, weights[name + ".final_layer_norm.weight"])


def generate(data, tokenizer, prompt):
    """Greedy FLAN-T5-small, untied output projection. No sampling or tools."""
    tokenizer.no_padding()
    tokenizer.no_truncation()
    ids = tokenizer.encode(prompt, add_special_tokens=False).ids
    require(0 < len(ids) <= 63, "Use a shorter prompt. FLAN allows 63 input tokens.")
    weights = _weights(data)
    memory = _stack(weights, ids + [1])
    decoded = [0]
    for _ in range(24):
        logits = _stack(weights, decoded, memory)[-1] @ weights["lm_head.weight"].T
        require(np.isfinite(logits).all(), "Invalid model output.")
        token = int(logits.argmax())
        if token == 1:
            break
        decoded.append(token)
    answer = tokenizer.decode(decoded[1:], skip_special_tokens=True).strip()
    require(bool(answer), "The model returned no text.")
    return {"answer": answer[:1024], "tokens": len(decoded) - 1, "truncated": len(decoded) == 25}


def bge_encoder(data):
    """BGE-small-en-v1.5. Keep F32 views, avoiding extra graph copies on small PCs."""
    weights = _weights(data)

    def norm(x, prefix):
        centered = x - x.mean(axis=-1, keepdims=True)
        y = centered / np.sqrt((centered * centered).mean(axis=-1, keepdims=True) + 1e-12)
        return y * weights[prefix + ".weight"] + weights[prefix + ".bias"]

    def linear(x, prefix):
        return x @ weights[prefix + ".weight"].T + weights[prefix + ".bias"]

    def heads(x, prefix):
        b, length = x.shape[:2]
        return linear(x, prefix).reshape(b, length, 12, 32).transpose(0, 2, 1, 3)

    def encode(ids, mask):
        x = (weights["embeddings.word_embeddings.weight"][ids]
             + weights["embeddings.token_type_embeddings.weight"][0]
             + weights["embeddings.position_embeddings.weight"][:ids.shape[1]])
        x = norm(x, "embeddings.LayerNorm")
        for i in range(12):
            layer = f"encoder.layer.{i}."
            att = layer + "attention.self."
            q, k, v = (heads(x, att + name) for name in ("query", "key", "value"))
            logits = (q @ k.swapaxes(-1, -2)) / math.sqrt(32)
            logits = np.where(mask[:, None, None, :], logits, -np.inf)
            prob = np.exp(logits - logits.max(axis=-1, keepdims=True))
            prob /= prob.sum(axis=-1, keepdims=True)
            joined = (prob @ v).transpose(0, 2, 1, 3).reshape(x.shape)
            out = layer + "attention.output."
            x = norm(x + linear(joined, out + "dense"), out + "LayerNorm")
            hidden = linear(x, layer + "intermediate.dense")
            # Exact GELU without introducing SciPy or loading a second runtime.
            scaled = (hidden / math.sqrt(2)).ravel()
            erf = np.fromiter(map(math.erf, scaled), dtype=np.float32, count=hidden.size)
            hidden *= 0.5 * (1 + erf.reshape(hidden.shape))
            x = norm(x + linear(hidden, layer + "output.dense"), layer + "output.LayerNorm")
        return x[:, 0, :]

    return encode
