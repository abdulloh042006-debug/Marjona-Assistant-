"""Read the v1 hand-off as untrusted metadata. Never import, extract or fetch it."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

REGISTRY = "jarvis-integration/JARVIS-AI-REGISTRY.json"
CHECKSUMS = "jarvis-integration/REGISTRY-SHA256.txt"
SKILLS = "universal-skills/ALL-SKILL-INDEX.csv"
PRIORITY = "universal-skills/CURATED-UNIVERSAL-SKILLS.csv"
SOURCES = "source-archives-index.csv"
MIB = 1024 * 1024


class Blocked(ValueError):
    """Safe, fixed messages only. Never echo prompts, paths or parser exceptions."""


def require(condition, message="Invalid archive metadata."):
    if not condition:
        raise Blocked(message)


def token(value, pattern=r"[a-zA-Z0-9_.+-]{1,100}"):
    require(isinstance(value, str) and re.fullmatch(pattern, value))
    return value


def relative(name):
    token(name, r"[a-zA-Z0-9_./+-]{1,512}")
    parts = name.split("/")
    require(len(parts) <= 16 and all(p not in ("", ".", "..") for p in parts))
    return name


@contextmanager
def directory(root):
    """Anchor every path component to an open directory. Never follow symlinks."""
    path = Path(root)
    require(path.is_absolute() and ".." not in path.parts and len(path.parts) > 1,
            "Choose an absolute local archive folder.")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open("/", flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def regular(root, name):
    parts = relative(name).split("/")
    with directory(Path(root).joinpath(*parts[:-1])) as parent:
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        try:
            info = os.fstat(fd)
            require(stat.S_ISREG(info.st_mode), "Only regular local files are allowed.")
            yield fd, info.st_size
        finally:
            os.close(fd)


def read(root, name, limit, *, digest=None):
    with regular(root, name) as (fd, size):
        require(0 < size <= limit, "Archive file size outside limits.")
        with open(fd, "rb", closefd=False) as stream:
            data = stream.read(size)
            require(len(data) == size and not stream.read(1), "Archive changed. Please refresh.")
    if digest:
        require(hashlib.sha256(data).hexdigest() == digest, "File digest mismatch.")
    return data


def _local_folder(root):
    # Do not silently trigger a mirror download, even during a metadata scan.
    message = "Use a local cache for this archive. Mounted mirrors are disabled."
    require("teledrive" not in (part.casefold() for part in root.parts), message)
    for line in Path("/proc/self/mountinfo").read_text().splitlines():
        info, _, rest = line.partition(" - ")
        kind = rest.split()[0]
        if kind.startswith("fuse") or kind in {"nfs", "nfs4", "cifs", "smb3", "9p", "ceph", "autofs"}:
            mount = Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), info.split()[4]))
            require(not root.is_relative_to(mount) and not mount.is_relative_to(root), message)


def size_of(root, name):
    try:
        parts = relative(name).split("/")
        with directory(Path(root).joinpath(*parts[:-1])) as parent:
            info = os.stat(parts[-1], dir_fd=parent, follow_symlinks=False)
            return info.st_size if stat.S_ISREG(info.st_mode) else -1
    except (OSError, Blocked):
        return -1


def _unique(pairs):
    result = {}
    for k, v in pairs:
        require(k not in result)
        result[k] = v
    return result


def _positive(value, maximum):
    require(type(value) is int and 0 < value <= maximum)
    return value


def _rows(indexes, name, limit=4096):
    raw = indexes[name]
    require(raw is not None)
    data = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(data, newline=""), strict=True)
    fields = reader.fieldnames or []
    require(1 <= len(fields) <= 20 and len(fields) == len(set(fields)))
    for i, row in enumerate(reader):
        require(i < limit and None not in row and all(
            isinstance(v, str) and len(v) <= 1024 for v in row.values()))
        yield row


@dataclass(frozen=True)
class Model:
    name: str
    kind: str
    role: str
    revision: str
    license: str
    routing: str
    paths: tuple[str, ...]
    size: int
    present: bool


@dataclass(frozen=True)
class Skill:
    name: str
    category: str
    source: str
    member: str
    digest: str
    license_notice: str
    priority: bool
    present: bool


@dataclass(frozen=True)
class Source:
    name: str
    category: str
    revision: str
    path: str
    digest: str
    present: bool


@dataclass(frozen=True)
class Catalog:
    root: Path
    snapshot: str
    models: tuple[Model, ...]
    skills: tuple[Skill, ...]
    sources: tuple[Source, ...]
    warnings: tuple[str, ...]

    def model(self, name):
        for item in self.models:
            if item.name == name:
                return item
        raise Blocked("Model is absent from this catalog.")

    def summary(self):
        counts = {}
        for name, rows in (
            ("models", [m for m in self.models if m.kind == "models"]),
            ("datasets", [m for m in self.models if m.kind == "datasets"]),
            ("skills", self.skills),
            ("priority", [s for s in self.skills if s.priority]),
            ("code", self.sources),
        ):
            counts[name] = {"catalogued": len(rows), "present": sum(r.present for r in rows)}
        return counts


def _models(root, rows):
    require(isinstance(rows, list) and 0 < len(rows) <= 256)
    seen = set()
    total = 0
    for row in rows:
        require(isinstance(row, dict) and row["auto_load"] is False)
        name = token(row["id"], r"[A-Za-z0-9_.+-]{1,100}/[A-Za-z0-9_.+-]{1,100}")
        require(name not in seen)
        seen.add(name)
        kind, role, route = row["kind"], token(row["role"]), row["routing"]
        require(kind in ("models", "datasets"))
        require(route in ("candidate_cpu", "manual_only", "remote_compute_or_manual", "data_only"))
        require((kind == "datasets") == (role == "dataset") == (route == "data_only"))
        revision = token(row["revision"], r"[a-f0-9]{40}")
        license_id = token(row["license"])
        size = _positive(row["size_bytes"], 1 << 42)
        paths = row["paths"]
        require(isinstance(paths, list) and len(paths) == _positive(row["verified_files"], 512))
        total += len(paths)
        require(total <= 4096)
        folder = name.replace("/", "--")
        prefix = f"{kind}/{folder}/{revision}/"
        if role in ("image_generation", "video_generation"):
            medium = role.split("_")[0]
            prefix = f"multimedia/{medium}/models/{folder}/"
        require(all(relative(p).startswith(prefix) for p in paths))
        require(len(paths) == len(set(paths)))
        sizes = [size_of(root, path) for path in paths]
        yield Model(name, kind, role, revision, license_id, route, tuple(paths), size,
                    min(sizes) >= 0 and sum(sizes) == size)


def _skill_key(row):
    source = row["source_archive"]
    if source != "original user archive":
        relative(source)
        require(source.endswith(".tar.gz"))
    member = relative(row["upstream_path"])
    require(member == "SKILL.md" or member.endswith("/SKILL.md"))
    return (token(row["sha256"], r"[a-f0-9]{64}"), token(row["skill"]), source, member)


def _skills(root, spec, indexes):
    require(isinstance(spec, dict) and spec["path"] == SKILLS and spec["priority_path"] == PRIORITY)
    require(spec["automatic_activation"] is False and spec["candidates_require_review"] is True)
    priority = {}
    for row in _rows(indexes, PRIORITY, 256):
        key = _skill_key(row)
        require(key not in priority)
        priority[key] = token(row["domain"])
    require(type(spec["priority_count"]) is int and len(priority) == spec["priority_count"])
    skills, presence = {}, {}
    for row in _rows(indexes, SKILLS):
        key = digest, name, source, member = _skill_key(row)
        domain = priority.pop(key, None)
        if source not in presence:
            require(len(presence) < 256)
            presence[source] = source != "original user archive" and size_of(root, source) > 0
        # Multiple upstreams may carry identical content. Keep the curated provenance.
        if digest not in skills or domain:
            notice = row["license_notice"]
            require(notice.isprintable() or not notice)
            skills[digest] = Skill(name, domain or token(row["category"]), source, member,
                                   digest, notice, bool(domain), presence[source])
    require(not priority and len(skills) == _positive(spec["unique_count"], 4096))
    require(sum(s.priority for s in skills.values()) == spec["priority_count"])
    return tuple(sorted(skills.values(), key=lambda s: (not s.priority, s.name.casefold())))


def _sources(root, indexes):
    for row in _rows(indexes, SOURCES, 512):
        name = token(row["repo"], r"[a-zA-Z0-9_.+-]+/[a-zA-Z0-9_.+-]+")
        revision = token(row["commit"], r"[a-f0-9]{40}")
        path = "source-archives/" + token(row["filename"])
        category = token(row["category"], r"[a-zA-Z0-9_ ./+-]{1,100}")
        available = row["status"] == "verified"
        digest = token(row["sha256"], r"[a-f0-9]{64}") if available else ""
        if available:
            size = int(token(row["bytes"], r"[0-9]{1,12}"))
            available = size > 0 and size_of(root, path) == size
        yield Source(name, category, revision, path, digest, available)


_BAD_DATA = (OSError, KeyError, TypeError, ValueError, IndexError, csv.Error, RecursionError)


def load(root):
    """Fail closed on model metadata. A broken optional index disables only that tab."""
    try:
        root = Path(root)
        _local_folder(root)
        sums = read(root, CHECKSUMS, 4096).decode("ascii").splitlines()
        hashes = [line.split()[0] for line in sums
                  if re.fullmatch(r"[a-f0-9]{64}  " + re.escape(REGISTRY), line)]
        require(len(hashes) == 1, "Missing or ambiguous registry checksum.")
        raw = read(root, REGISTRY, MIB, digest=hashes[0])
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        require(isinstance(doc, dict) and type(doc["schema_version"]) is int
                and doc["schema_version"] == 1, "Unsupported registry version.")
        policy = doc["runtime_policy"]
        require(policy["auto_load"] is False and policy["local_memory_guard_required"] is True
                and policy["use_local_cache_for_inference"] is True
                and type(policy["max_concurrent_heavy_models"]) is int
                and policy["max_concurrent_heavy_models"] == 1
                and policy["camera_requires_consent"] is True
                and policy["remote_requires_explicit_config_and_budget"] is True
                and policy["keep_default_voice"] == "Aoede", "Unsafe archive defaults.")
        models = tuple(_models(root, doc["models_and_datasets"]))
    except Blocked:
        raise
    except _BAD_DATA:
        raise Blocked("Registry unavailable. Check the local folder and v1 hand-off.") from None
    # Hash exactly the bytes parsed, including optional indexes. Bind names and
    # missing markers so swapping or dropping a file changes the snapshot too.
    indexes = {REGISTRY: raw}
    for name in (SKILLS, PRIORITY, SOURCES):
        try:
            indexes[name] = read(root, name, 2 * MIB)
        except (OSError, Blocked):
            indexes[name] = None
    digests = {name: hashlib.sha256(data).hexdigest() if data is not None else None
               for name, data in indexes.items()}
    snapshot = hashlib.sha256(json.dumps(digests, sort_keys=True,
                                         separators=(",", ":")).encode("ascii")).hexdigest()
    warnings = []
    try:
        skills = _skills(root, doc["skill_index"], indexes)
    except _BAD_DATA:
        skills = ()
        warnings.append("Skill indexes missing or inconsistent. Skills disabled.")
    try:
        sources = tuple(_sources(root, indexes))
        require(bool(sources))
    except _BAD_DATA:
        sources = ()
        warnings.append("Code index missing or inconsistent. Code disabled.")
    return Catalog(root, snapshot, models, skills, sources, tuple(warnings))


def check_current(catalog):
    """Re-read off the GUI thread before using a displayed choice."""
    require(load(catalog.root) == catalog, "Registry changed. Please refresh.")
