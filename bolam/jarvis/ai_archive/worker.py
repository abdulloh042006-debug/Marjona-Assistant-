"""Private local worker. Model inputs are verified bytes, never executable files."""
from __future__ import annotations

import fcntl
import json
import os
import resource
import sys
import time
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ai_archive.catalog import Blocked, MIB, directory, load, read, require
from ai_archive.policy import BGE, FLAN, check_cpu, check_shortlist, prompt_text


def mini_encoder(graph):
    import numpy as np
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    options.enable_cpu_mem_arena = False
    options.enable_mem_pattern = False
    options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
    ort.disable_telemetry_events()
    session = ort.InferenceSession(graph, sess_options=options, providers=["CPUExecutionProvider"])
    session.disable_fallback()
    require(session.get_providers() == ["CPUExecutionProvider"], "CPU runtime unavailable.")
    inputs = {field.name for field in session.get_inputs()}

    def encode(ids, mask):
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in inputs:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = session.run(None, feed)[0]
        return (hidden * mask[..., None]).sum(axis=1) / mask.sum(axis=1, keepdims=True)

    return encode


def rank(name, graph, tokenizer, prompt, skills):
    """Cosine retrieval over curated names and domains. No skill contents enter a model."""
    import numpy as np

    candidates = [s for s in skills if s.priority and s.present]
    require(0 < len(candidates) <= 96, "Priority skill shortlist unavailable or too large.")
    if name == BGE:
        from ai_archive.numpy_models import bge_encoder

        encode = bge_encoder(graph)
    else:
        encode = mini_encoder(graph)
    tokenizer.enable_truncation(max_length=32)
    tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
    if name == BGE:
        prompt = "Represent this sentence for searching relevant passages: " + prompt
    sentences = [prompt] + [
        (s.name.replace("-", " ") + " " + s.category.replace("-", " ")) for s in candidates
    ]
    vectors = []
    for start in range(0, len(sentences), 2):
        batch = tokenizer.encode_batch(sentences[start:start + 2])
        ids = np.asarray([x.ids for x in batch], dtype=np.int64)
        mask = np.asarray([x.attention_mask for x in batch], dtype=np.int64)
        pooled = encode(ids, mask)
        norms = np.linalg.norm(pooled, axis=1, keepdims=True)
        require(np.isfinite(norms).all() and (norms > 0).all(), "Invalid embedding.")
        vectors.extend(pooled / norms)
    scores = np.asarray(vectors[1:]) @ vectors[0]
    return {"ranked": [{"skill": candidates[i].name, "sha256": candidates[i].digest,
                        "cosine": round(float(scores[i]), 5)}
                       for i in np.argsort(-scores, kind="stable")[:5]], "compared": len(candidates)}


def execute(request):
    require(request.get("approved") is True, "Permission required.")
    prompt = prompt_text(request["prompt"])
    with directory(request["root"]) as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Blocked("This archive is already busy.") from None
        cat = load(request["root"])
        require(cat.snapshot == request["snapshot"], "Registry changed. Please refresh.")
        model = cat.model(request["model"])
        check_shortlist(model, cat)
        pin, graph, tokenizer = check_cpu(model)
        limit = pin.limit_mib * MIB
        resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
        from tokenizers import Tokenizer

        codec = Tokenizer.from_buffer(read(cat.root, tokenizer, pin.tokenizer_bytes,
                                           digest=pin.tokenizer_sha256))
        weights = read(cat.root, graph, pin.graph_bytes, digest=pin.graph_sha256)
        if model.name == FLAN:
            from ai_archive.numpy_models import generate

            return generate(weights, codec, prompt)
        return rank(model.name, weights, codec, prompt, cat.skills)


def main():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (18, 20))
    os.nice(10)
    start = time.monotonic()
    request = json.loads(sys.stdin.buffer.read(8192))
    try:
        result = execute(request)
        result["elapsed_ms"] = round((time.monotonic() - start) * 1000)
        result["peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result["device"] = "CPU"
    except Blocked as exc:
        result = {"error": str(exc)}
    except MemoryError:
        result = {"error": "CPU memory ceiling reached. Nothing retried."}
    except Exception:
        result = {"error": "CPU inference failed. Check the pinned files and local dependencies."}
    print(json.dumps({"model": request["model"], **result}, allow_nan=False))


if __name__ == "__main__":
    main()
