"""Resource pairing for every outcome of the native X11 lookup, without a display."""
import ctypes
import os
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from core import presence


@pytest.mark.parametrize("case", ("success", "query_false", "query_error", "display_null",
                                  "root_error", "alloc_null", "alloc_error", "free_error"))
def test_display_and_info_are_released(case):
    display = 0 if case == "display_null" else 123
    info = None if case == "alloc_null" else SimpleNamespace(contents=SimpleNamespace(idle=1234))
    x11 = SimpleNamespace(XOpenDisplay=Mock(return_value=display), XCloseDisplay=Mock(),
                          XDefaultRootWindow=Mock(return_value=4), XFree=Mock())
    xss = SimpleNamespace(XScreenSaverAllocInfo=Mock(return_value=info),
                          XScreenSaverQueryInfo=Mock(return_value=case != "query_false"))
    errors = {"root_error": x11.XDefaultRootWindow, "alloc_error": xss.XScreenSaverAllocInfo,
              "query_error": xss.XScreenSaverQueryInfo, "free_error": x11.XFree}
    if case in errors:
        errors[case].side_effect = RuntimeError(case)

    with (patch.object(presence, "_SYSTEM", "Linux"), patch.dict(os.environ, {"DISPLAY": ":mock"}),
          patch.object(ctypes.util, "find_library", side_effect=lambda n: n),
          patch.object(ctypes, "CDLL", side_effect=lambda n: x11 if n == "X11" else xss)):
        for _ in range(300):
            assert presence.os_idle_seconds() == (1.234 if case == "success" else None)

    assert x11.XOpenDisplay.call_count == 300
    assert x11.XCloseDisplay.call_count == (300 if display else 0)
    assert x11.XFree.call_count == (300 if case in ("success", "query_false", "query_error", "free_error") else 0)
    if x11.XFree.called:
        x11.XFree.assert_called_with(info)
    if display:
        x11.XCloseDisplay.assert_called_with(display)
