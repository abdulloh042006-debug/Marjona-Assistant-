"""A catalog entry can describe a candidate. Only these exact bytes may run."""
from __future__ import annotations

import importlib.util
import sys
from dataclasses import dataclass
from pathlib import Path

from .catalog import Blocked, MIB, require

MINI = "sentence-transformers/all-MiniLM-L6-v2"
BGE = "BAAI/bge-small-en-v1.5"
FLAN = "google/flan-t5-small"


@dataclass(frozen=True)
class CpuModel:
    revision: str
    license: str
    role: str
    min_free_mib: int
    limit_mib: int
    graph: str
    graph_bytes: int
    graph_sha256: str
    tokenizer_bytes: int
    tokenizer_sha256: str


# Independent pins from the local snapshot's HF-local-SHA256.txt. The registry
# cannot choose a graph, tokenizer, module, interpreter or runtime flags.
CPU = {
    MINI: CpuModel(
        "1110a243fdf4706b3f48f1d95db1a4f5529b4d41", "apache-2.0", "embeddings",
        1280, 320, "onnx/model_quint8_avx2.onnx", 23046789,
        "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
        466247, "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
    ),
    BGE: CpuModel(
        "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a", "mit", "embeddings",
        1920, 352, "model.safetensors", 133466304,
        "3c9f31665447c8911517620762200d2245a2518d6e7208acc78cd9db317e21ad",
        711396, "d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66",
    ),
    FLAN: CpuModel(
        "0fc9ddf78a1e988dac52e2dac162b0ede4fd74ab", "apache-2.0", "text",
        1792, 512, "model.safetensors", 307867048,
        "495fa51e204676f1a857a9fc13c4c89f3f5ba9f480b898cebca02add25e6d749",
        2424064, "fe2ebbbbde2985be723e0ce18217853e4020c5e9d35bd07be2c27ab9d3ead57a",
    ),
}


def available_mib():
    """Host headroom must protect the rest of the desktop, even in a small sandbox."""
    try:
        return next(int(s.split()[1]) // 1024 for s in Path("/proc/meminfo").read_text().splitlines()
                    if s.startswith("MemAvailable:"))
    except (OSError, ValueError, IndexError, StopIteration):
        return 0


def cgroup_mib():
    """A second, independent bound for this job, including all v2 ancestors."""
    try:
        free = available_mib()
        mount = Path("/sys/fs/cgroup")
        if (mount / "cgroup.controllers").exists():
            group = next(s[3:] for s in Path("/proc/self/cgroup").read_text().splitlines()
                         if s.startswith("0::"))
            if ".." in Path(group).parts:
                return 0
            current = mount / group.lstrip("/")
            while True:
                limit = current / "memory.max"
                if limit.exists():
                    value = limit.read_text().strip()
                    if value != "max":
                        used = int((current / "memory.current").read_text())
                        free = min(free, (int(value) - used) // MIB)
                if current == mount:
                    break
                current = current.parent
        return max(0, free)
    except (OSError, ValueError, IndexError, StopIteration):
        return 0


def cpu_files(model):
    pin = CPU.get(model.name)
    require(pin and model.kind == "models" and model.routing == "candidate_cpu"
            and (model.role, model.revision, model.license) == (pin.role, pin.revision, pin.license),
            "Catalog only. No reviewed CPU route for this revision and license.")
    prefix = f"models/{model.name.replace('/', '--')}/{pin.revision}/"
    graph, tokenizer = prefix + pin.graph, prefix + "tokenizer.json"
    require(model.present and graph in model.paths and tokenizer in model.paths,
            "Local snapshot is incomplete. No download or fallback.")
    return pin, graph, tokenizer


def check_shortlist(model, catalog):
    if model.role == "embeddings":
        available = sum(s.priority and s.present for s in catalog.skills)
        require(0 < available <= 96, "Priority skill shortlist unavailable or too large.")


def check_cpu(model):
    pin, graph, tokenizer = cpu_files(model)
    require(sys.platform == "linux", "CPU worker requires Linux.")
    require(available_mib() >= pin.min_free_mib,
            f"CPU route needs {pin.min_free_mib} MiB available. Nothing loaded.")
    # Reserve the worker's entire virtual address ceiling plus parent overhead.
    require(cgroup_mib() >= pin.limit_mib + 64,
            "Insufficient cgroup headroom for a bounded CPU worker.")
    if model.name == MINI:
        try:
            flags = Path("/proc/cpuinfo").read_text().split()
        except OSError:
            flags = []
        require("avx2" in flags, "MiniLM INT8 requires AVX2.")
    modules = ["tokenizers", "numpy"]
    if model.name == MINI:
        modules.append("onnxruntime")
    if not all(importlib.util.find_spec(m) for m in modules):
        raise Blocked("Missing local CPU dependency. Nothing installed.")
    return pin, graph, tokenizer


def prompt_text(value):
    require(isinstance(value, str) and value.isprintable() and 1 <= len(value.strip()) <= 512
            and len(value) <= 512, "Enter one line of text, up to 512 characters.")
    return value.strip()
