"""Route generic camera requests into consent-gated local eyes, not xdg-open."""
from pathlib import Path
import sys
root=Path(sys.argv[1]).resolve()
def edit(name,fn):
    p=root/name;s=p.read_text();new=fn(s)
    if new!=s:
        backup=p.with_suffix(p.suffix+'.pre-camera-alias')
        if not backup.exists():backup.write_text(s)
        compile(new,str(p),'exec');p.write_text(new)
def main(s):
    if "original_tool_name = name" in s:return s.replace('id=fc.id, name=name, response={"result": result}, **_extra','id=fc.id, name=original_tool_name, response={"result": result}, **_extra')
    old='''        name = str(fc.name or "")
        args = fc.args or {}
'''
    assert old in s
    s=s.replace(old,'''        name = str(fc.name or "")
        original_tool_name = name
        args = fc.args or {}
        if name == "open_app":
            from actions.vision_local.entry import camera_alias
            if camera_alias(args.get("app_name")):
                name = "screen_process"
                args = {"angle": "camera", "mode": "auto", "text": "Open a single local camera view and report whether capture succeeded."}
''',1)
    old="return types.FunctionResponse(id=fc.id, name=name, response=response)"
    assert old in s
    return s.replace(old,"return types.FunctionResponse(id=fc.id, name=original_tool_name, response=response)",1).replace('id=fc.id, name=name, response={"result": result}, **_extra','id=fc.id, name=original_tool_name, response={"result": result}, **_extra')
def open_app(s):
    if "camera_alias(spoken)" not in s:
        old="    if answer := _open_file(player, spoken):"
        assert old in s
        s=s.replace(old,'''    from actions.vision_local.entry import camera_alias
    if camera_alias(spoken):
        return outcome.failed("open_app", "Use screen_process with angle=camera for JARVIS local camera. Do not launch a Camera URI.")
'''+old,1)
    # Do not invoke an external URI handler for plain unresolved application labels.
    old='''    try:
        result = subprocess.run(["xdg-open", app_name], capture_output=True, timeout=5)
        if result.returncode == 0:
            return True
    except Exception:
        pass
'''
    new='''    # xdg-open expects a file or an actual URI, not a bare application name.
    import re
    if os.path.exists(app_name) or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:.+",app_name):
        try:
            result = subprocess.run(["xdg-open", app_name], capture_output=True, timeout=5)
            if result.returncode == 0:
                return True
        except Exception:
            pass
'''
    if old in s:s=s.replace(old,new,1)
    s=s.replace('"Opens an application on this computer. Use whenever the user asks to "','"Opens an application on this computer. To look through JARVIS camera use screen_process, not open_app Camera. Use whenever the user asks to "',1)
    return s
def entry(s):
    if "def camera_alias(" not in s:
        s=s.replace("def available_kib():",'''def camera_alias(value):
    return isinstance(value,str) and value.strip().casefold().rstrip(":") in {"camera","kamera","webcam","web camera","veb kamera","camera app","kamerani","камера","веб камера","веб-камера","камеру"}
def available_kib():''',1)
    if "show_camera_frame" not in s:
        s=s.replace("return _capture_camera()[0]",'''frame,mime=_capture_camera()
            # Explicit local one-frame preview only; never stream, record or upload.
            preview=getattr(owner.ui,"show_camera_frame",None)
            if callable(preview):
                try:preview(frame)
                except (RuntimeError,AttributeError):pass
            return frame''',1)
    return s
def gui(s):
    if "# Release the one-shot camera pixmap" in s:return s
    anchor="    def show_frame(self, img_bytes: bytes) -> None:\n        px = QPixmap()"
    assert anchor in s
    return s.replace(anchor,'''    def hideEvent(self, event):
        # Release the one-shot camera pixmap when the preview goes away.
        if hasattr(self,"_img_lbl"):self._img_lbl.clear()
        if hasattr(self,"_timer"):self._timer.stop()
        super().hideEvent(event)

'''+anchor,1)
edit("main.py",main);edit("actions/open_app.py",open_app);edit("actions/vision_local/entry.py",entry);edit("gui/app/main_window.py",gui)
import shutil
shutil.copy2(Path(__file__).with_name("test_camera_alias.py"),root/"tests/test_camera_alias.py")
print("CAMERA_ALIAS_ROUTE_INSTALLED",root)
