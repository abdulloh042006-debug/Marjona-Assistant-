"""Human review only. No archive is installed, imported or added to JARVIS skills."""
from __future__ import annotations

import hashlib
import io
import tarfile

from .catalog import Blocked, MIB, read, require

ARCHIVE = "universal-skills/engineering/sources/obra--superpowers-522986dabe61.tar.gz"
ARCHIVE_SHA = "b45c9fc95dcee3f1bbad6b102cacc344e75e019aad38ed1452913193a9ce2cd7"
PREFIX = "superpowers-522986dabe61efd8bee711a6ffe30df679cf6195/"
LICENSE_SHA = "a37e0e9697144819e1d965176ac4ae5bc3fa02d11e7812036bbcadf6dafe2400"
NAME = "verification-before-completion"
MEMBER = "skills/" + NAME + "/SKILL.md"
SKILL_SHA = "2befe7fc55bcadaa3d97dd9e8efeb633d2561c0ebe74c5a8b17c4d9e7e4520b3"


def can_preview(skill):
    return (skill.present and skill.priority
            and (skill.name, skill.digest, skill.source, skill.member, skill.license_notice)
            == (NAME, SKILL_SHA, ARCHIVE, MEMBER, PREFIX + "LICENSE"))


def _member(archive, path, expected):
    member = archive.getmember(PREFIX + path)
    require(member.isreg() and member.size <= 8192, "Unexpected review member.")
    data = archive.extractfile(member).read(8193)
    require(hashlib.sha256(data).hexdigest() == expected, "Review digest mismatch.")
    return data.decode("utf-8")


def preview(catalog, skill, *, approved=False):
    require(approved is True and skill in catalog.skills and can_preview(skill),
            "Only an explicitly approved, reviewed document can be displayed.")
    try:
        # Pinned compressed bytes before parsing, exact regular members only.
        # Never extract files, execute scripts, render HTML, or send text to an AI.
        data = read(catalog.root, ARCHIVE, 586047, digest=ARCHIVE_SHA)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
            license_text = _member(archive, "LICENSE", LICENSE_SHA)
            return _member(archive, MEMBER, SKILL_SHA) + "\n\n" + license_text
    except (OSError, UnicodeError, KeyError, tarfile.TarError):
        raise Blocked("Reviewed file unavailable. Nothing opened.") from None


def verify_source(catalog, source, *, approved=False):
    require(approved is True and source in catalog.sources and source.present and source.digest,
            "Select an available code archive to check it.")
    # Index agreement is not a trust decision. Do not even unpack code archives.
    try:
        read(catalog.root, source.path, 32 * MIB, digest=source.digest)
    except OSError:
        raise Blocked("Code archive unavailable.") from None
    return source.digest
