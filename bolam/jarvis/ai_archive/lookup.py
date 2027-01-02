"""Deterministic metadata queries. No model import, archive unpacking or tool calls."""
from __future__ import annotations

import re
import unicodedata

# Name, index provenance and SKILL.md digest reviewed for discovery only.
# No entry in this list grants permission to preview, install or invoke it.
_DESIGN = "design-studio/agent-skills/sources/"
_PLUGINS = _DESIGN + "openai--plugins-e9ae26d8afef.tar.gz"
DESIGN = {
    "frontend-design": (
        _DESIGN + "anthropics--skills-719bc4d77075.tar.gz", "skills/frontend-design/SKILL.md",
        "d91970639e9f5c37682ac7ab60094d35f1c7c1f38d731bd56396563aee10c1d3"),
    "frontend-ui-engineering": (
        "universal-skills/engineering/sources/addyosmani--agent-skills-abeb209c43eb.tar.gz",
        "skills/frontend-ui-engineering/SKILL.md",
        "61c733769a0af845fdb496bced5ee3e308d7e0491eec8d829b4a90e59b4b853c"),
    "expo-ui": (
        _DESIGN + "expo--skills-759923e0f388.tar.gz", "plugins/expo/skills/expo-ui/SKILL.md",
        "c859c225a553ea16adb5d42146db405983adf01325c8164f03686679931d79ab"),
    "building-native-ui": (
        _PLUGINS, "plugins/expo/skills/building-native-ui/SKILL.md",
        "6c0ae7dbd727a0d8092990508b65539ae52785e9e20f3a0ce1c3f0edf8178c6b"),
    "threejs-data-visualization": (
        _PLUGINS, "plugins/build-web-data-visualization/skills/threejs-data-visualization/SKILL.md",
        "bc3141b5d655b6c222d180d668010d9246e1dfb77e9f433450cf560876036917"),
}
_WEB = ("frontend-design", "frontend-ui-engineering")
_MOBILE = ("expo-ui", "building-native-ui")
_THREE = ("threejs-data-visualization",)
_REVIEW = ("code-review", "requesting-code-review")
_ALIASES = {
    "kodni korib chiq": _REVIEW, "kodni tekshir": _REVIEW, "kodni tekshiring": _REVIEW,
    "kodni korib chiqing": _REVIEW, "kodni tahlil qil": _REVIEW, "kod tekshir": _REVIEW,
    "xatoni topish": ("systematic-debugging",), "xatoni top": ("systematic-debugging",),
    "xatoni tuzat": ("systematic-debugging",), "test yoz": ("test-driven-development",),
    "test yozish": ("test-driven-development",), "test yozib ber": ("test-driven-development",),
    "veb dizayn": _WEB, "veb sayt dizayni": _WEB, "web dizayn": _WEB, "web design": _WEB,
    "sayt yarat": _WEB, "sayt dizayni": _WEB, "mobil ilova": _MOBILE, "mobil dizayn": _MOBILE,
    "mobil ilova dizayni": _MOBILE, "mobile design": _MOBILE, "3d dizayn": _THREE,
    "3d model": _THREE, "3d design": _THREE, "3d": _THREE,
    "responsive web and mobile frontend ui design": _WEB + _MOBILE,
}


def normalize(text):
    text = unicodedata.normalize("NFKC", text[:512]).casefold()
    text = re.sub(r"['‘’ʻʼ\x60´]", "", text)
    return " ".join(re.findall(r"[^\W_]+", text))


def design(skill):
    return skill.present and DESIGN.get(skill.name) == (skill.source, skill.member, skill.digest)


def route(text):
    """Return a catalog tab and exact suggested names or a deferred media role."""
    key = normalize(text)
    if key in ("videoni yarat", "video yarat", "video tayyorla", "video yasab ber"):
        return "models", ("video_generation",)
    if key in ("rasm chiz", "rasm yarat", "surat yarat"):
        return "models", ("image_generation",)
    names = _ALIASES.get(key)
    if names:
        return ("design" if names[0] in DESIGN else "priority"), names
    for name in DESIGN:
        if key == normalize(name):
            return "design", (name,)
    return "skills", ()


def search(catalog, text, group=None):
    """Exact matches first. Uzbek aliases are limited to present curated entries."""
    tab, names = route(text)
    group = group or tab
    if tab == "models":
        return [m for m in catalog.models if m.kind == "models" and m.role in names] if group == tab else []
    if group not in ("priority", "skills", "design"):
        return []
    rows = [s for s in catalog.skills if group == "skills" or
            (s.priority if group == "priority" else design(s))]
    key = normalize(text)
    if not key:
        return [] if text.strip() else rows
    if names:
        return [s for name in names for s in rows if s.name == name and s.present
                and (design(s) if tab == "design" else s.priority)][:5]
    exact = [s for s in rows if normalize(s.name) == key]
    return exact or [s for s in rows if key in normalize(s.name + " " + s.category)]
