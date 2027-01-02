"""Optional private server bridge. No discovery, credentials, redirects or local fallback."""
from __future__ import annotations

import http.client
import json
import os
import re
import ssl
import socket
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from .catalog import Blocked, _unique, require
from .policy import prompt_text

DEADLINE_SECONDS = 12.0
_BUSY = threading.Lock()

# Exact reviewed Apache-2.0 model identities, never a role from an untrusted file alone.
SERVER_MODELS = {
    "Qwen/Qwen2.5-0.5B-Instruct": ("text", "7ae557604adf67be50417f59c2c2f167def9a775"),
    "Qwen/Qwen3-0.6B": ("text", "c1899de289a04d12100db370d81485cdf75e47ca"),
    "segmind/SSD-1B": ("image_generation", "60987f37e94cd59c36b1cba832b9f97b57395a10"),
    "THUDM/CogVideoX-2b": ("video_generation", "1137dacfc2c9c012bed6a0793f4ecf2ca8e7ba01"),
    "Wan-AI/Wan2.1-T2V-1.3B": ("video_generation", "37ec512624d61f7aa208f7ea8140a131f93afc9a"),
}


@dataclass(frozen=True)
class Request:
    origin: str
    model: str
    revision: str
    role: str
    prompt: str


def eligible(model):
    return (model.kind == "models" and model.license == "apache-2.0"
            and model.routing == ("candidate_cpu" if model.role == "text" else "remote_compute_or_manual")
            and SERVER_MODELS.get(model.name) == (model.role, model.revision))


def prepare(model, text):
    """Only the owner's launch environment can nominate one free server and model."""
    require(eligible(model), "No approved server adapter for this model.")
    require(os.environ.get("JARVIS_AI_SERVER_MODEL") == f"{model.name}@{model.revision}"
            and os.environ.get("JARVIS_AI_SERVER_BUDGET") == "0",
            "Configure an exact server model and a zero budget first.")
    origin = os.environ.get("JARVIS_AI_SERVER_ORIGIN", "")
    require(re.fullmatch(r"https://[a-z0-9.-]{1,253}(:[0-9]{1,5})?", origin),
            "A fixed HTTPS server origin is required.")
    require(origin == os.environ.get("JARVIS_AI_SERVER_REVIEWED_ORIGIN"),
            "Set the independently reviewed owner-controlled origin first.")
    url = urlsplit(origin)
    try:
        port = url.port
    except ValueError:
        raise Blocked("Invalid server port.") from None
    require(port != 0 and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", p)
                              for p in url.hostname.split("."))
            and url.hostname.split(".")[-1].isalpha() and "." in url.hostname
            and not url.hostname.endswith(".localhost"), "Use a named HTTPS server.")
    return Request(origin, model.name, model.revision, model.role, prompt_text(text))


def _exchange(connection, method, path, payload=None):
    body = None if payload is None else json.dumps(payload).encode()
    connection.request(method, path, body, {"Accept": "application/json", "Content-Type": "application/json"})
    response = connection.getresponse()
    require(response.status == 200 and response.getheader("Content-Type", "").split(";")[0] == "application/json",
            "Unexpected server response. Redirects are not followed.")
    raw = response.read(16385)
    require(len(raw) <= 16384, "Server response exceeds size limit.")
    data = json.loads(raw, object_pairs_hook=_unique)
    require(isinstance(data, dict) and type(data.get("cost_micros")) is int and data["cost_micros"] == 0,
            "Server did not confirm zero cost.")
    return data


def send(model, request, *, approved=False, permitted):
    """Call only after a native one-shot confirmation bound to the displayed request."""
    require(approved is True and permitted() is True, "Server permission required.")
    require(request == prepare(model, request.prompt), "Server settings changed. Please reconfirm.")
    end = time.monotonic() + DEADLINE_SECONDS
    job = _Job(end)
    require(_BUSY.acquire(blocking=False), "Another server check is still active.")
    try:
        thread = threading.Thread(target=job.run, args=(model, request, permitted), daemon=True)
        thread.start()
    except Exception:
        _BUSY.release()
        raise Blocked("Server check unavailable.") from None
    if not job.finished.wait(max(0, end - time.monotonic())):
        job.cancelled.set()
        # DNS resolution can be uninterruptible. Keep the single job slot until
        # cleanup, interrupt any connected socket and forbid a late submission.
        sock = getattr(job.connection, "sock", None)
        if sock is not None:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        if job.submitted:
            raise Blocked("Submission outcome unknown. Check the server before retrying.")
        raise Blocked("Server preflight timed out. Nothing submitted.")
    if job.error:
        raise Blocked(job.error)
    return job.result


class _Job:
    def __init__(self, end):
        self.end = end
        self.cancelled = threading.Event()
        self.finished = threading.Event()
        self.connection = self.result = None
        self.submitted = False
        self.error = ""

    def active(self):
        return not self.cancelled.is_set() and time.monotonic() < self.end

    def run(self, model, request, permitted):
        try:
            self.result = _send(self, model, request, permitted)
        except Blocked as exc:
            self.error = str(exc)
        except Exception:
            self.error = ("Submission outcome unknown. Check the server before retrying."
                          if self.submitted else "Server health check failed. Nothing submitted.")
        finally:
            _BUSY.release()
            self.finished.set()


def _send(job, model, request, permitted):
    url = urlsplit(request.origin)
    identity = {"model": request.model, "revision": request.revision, "role": request.role}
    connection = http.client.HTTPSConnection(url.hostname, url.port, timeout=5,
                                              context=ssl.create_default_context())
    job.connection = connection
    try:
        require(job.active(), "Server preflight timed out. Nothing submitted.")
        # No user text leaves the device during the capability and capacity check.
        status = _exchange(connection, "GET", "/v1/bolam/health")
        require(all(status.get(key) == value for key, value in identity.items())
                and all(status.get(k) is True for k in ("loaded", "resources_ok", "idle", "free_only")),
                "Server unavailable, busy, unverified or incompatible. Nothing submitted.")
        require(permitted() is True and request == prepare(model, request.prompt),
                "Server permission changed. Nothing submitted.")
        # Bind the POST to the verified TLS connection. Refuse a silent reconnect.
        require(connection.sock is not None, "Server closed after preflight. Nothing submitted.")
        connection.auto_open = 0
        job.submitted = True
        if not job.active():
            job.submitted = False
            raise Blocked("Server preflight timed out. Nothing submitted.")
        data = _exchange(connection, "POST", "/v1/bolam/run",
                         {**identity, "prompt": request.prompt, "max_cost_micros": 0})
        if request.role == "text":
            answer = data.get("answer")
            require(isinstance(answer, str) and 0 < len(answer.strip()) <= 2048, "Invalid text response.")
            return {"answer": answer}
        receipt = data.get("job_id")
        require(isinstance(receipt, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,96}", receipt), "Invalid job receipt.")
        return {"job_id": receipt}
    except (OSError, http.client.HTTPException, ValueError, RecursionError) as exc:
        if job.submitted:
            raise Blocked("Submission outcome unknown. Check the server before retrying.") from None
        if isinstance(exc, Blocked):
            raise
        raise Blocked("Server health check failed. Nothing submitted.") from None
    finally:
        connection.close()
