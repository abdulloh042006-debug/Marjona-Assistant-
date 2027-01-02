"""One short-lived, single-threaded CPU process per local request."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from .catalog import Blocked, require
from .policy import check_cpu, check_shortlist, prompt_text


def run(catalog, model_id, text, *, approved=False):
    require(approved is True, "Local run requires explicit permission.")
    model = catalog.model(model_id)
    check_shortlist(model, catalog)
    check_cpu(model)
    request = {"root": str(catalog.root), "snapshot": catalog.snapshot, "model": model_id,
               "prompt": prompt_text(text), "approved": True}
    # No prompt in argv, no provider credentials, home profile or plugin paths.
    env = {key: "1" for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS",
                                "RAYON_NUM_THREADS", "NUMEXPR_NUM_THREADS", "HF_HUB_OFFLINE")}
    env.update(CUDA_VISIBLE_DEVICES="", TOKENIZERS_PARALLELISM="false", LANG="C.UTF-8")
    try:
        process = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).with_name("worker.py").resolve())],
            cwd="/", input=json.dumps(request).encode(), stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=env, timeout=30, check=False,
        )
        if process.returncode != 0 or len(process.stdout) > 16384:
            raise ValueError
        result = json.loads(process.stdout)
        if not isinstance(result, dict) or result.get("model") != model_id:
            raise ValueError
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise Blocked("Local worker stopped or timed out. No fallback.") from None
    if "error" in result:
        raise Blocked(result["error"])
    return result
