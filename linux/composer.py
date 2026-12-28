#!/usr/bin/env python3
"""Optional local accessibility writer. Fail closed on missing/unverified composer."""
import hashlib,json,re,subprocess,sys,time,urllib.parse
from voicecore import clean_text,sensitive
LABELS={"message chatgpt","ask anything","send a message","type a message","message marjona","xabar yozing","xabar yuboring","savol bering"}
IDS={"prompt-textarea","chat-composer","composer-input","chat-input"}

def is_composer(role,focused,editable,visible,name,attrs,accessible_id,browser,doc_url):
    if not(focused and editable and visible) or role not in {"text","entry","paragraph","section"}:return False
    # No arbitrary field. Explicit recognized ChatGPT composer ID or field label only.
    # Weak generic labels still require verified ChatGPT origin for browser.
    name=(name or "").strip().casefold()
    ident=(accessible_id or "").casefold()
    markers={str(attrs.get(k,"")).strip().casefold() for k in ("id","html-id","class","placeholder","placeholder-text","aria-label")}
    if name not in LABELS and ident not in IDS and not (markers&(LABELS|IDS)):return False
    if browser:
        u=urllib.parse.urlsplit(doc_url or "")
        if u.scheme!="https" or u.hostname!="chatgpt.com" or u.netloc.casefold() not in {"chatgpt.com","chatgpt.com:443"}:return False
        if re.search(r"/(auth|login|signup|account|settings)(?:/|$)",u.path,re.I):return False
    return True

def focused_composer(pid,browser,editor=False):
    import gi
    gi.require_version("Atspi","2.0")
    from gi.repository import Atspi as A
    A.init()
    start=time.monotonic();count=0
    desktop=A.get_desktop(0)
    apps=[desktop.get_child_at_index(i) for i in range(min(desktop.get_child_count(),96))]
    app=[x for x in apps if x and x.get_process_id()==pid]
    if len(app)!=1:raise RuntimeError("Ilova accessibility orqali tasdiqlanmadi.")
    root=app[0]
    # Inspect states (not existing text), restricted to the one app and active frame(s).
    active=[]
    for i in range(min(root.get_child_count(),128)):
        c=root.get_child_at_index(i)
        if c and c.get_state_set().contains(A.StateType.ACTIVE):active.append((c,(i,)))
    if len(active)!=1:raise RuntimeError("Faol accessibility oynasi topilmadi.")
    stack=active;matches=[]
    while stack:
        if time.monotonic()-start>3 or count>1600:raise RuntimeError("Accessibility tekshiruvi chegarasiga yetdi.")
        obj,path=stack.pop();count+=1
        st=obj.get_state_set()
        focused=st.contains(A.StateType.FOCUSED)
        editable=st.contains(A.StateType.EDITABLE)
        visible=st.contains(A.StateType.SHOWING) and st.contains(A.StateType.VISIBLE)
        if focused and editable and visible:
            role=obj.get_role_name().casefold()
            if role not in {"text","entry","paragraph","section"}:continue
            aid=obj.get_accessible_id() or ""
            attrs=obj.get_attributes() or {}
            doc_url=""
            if browser:
                parent=obj
                for _ in range(25):
                    if parent is None:break
                    doc=parent.get_document_iface()
                    if doc:
                        try:doc_url=doc.get_attribute_value("DocURL") or ""
                        except Exception:doc_url=""
                        if doc_url:break
                    parent=parent.get_parent()
            valid_editor=editor and role=="text" and st.contains(A.StateType.MULTI_LINE)
            if valid_editor or (not editor and is_composer(role,focused,editable,visible,"",attrs,aid,browser,doc_url)):
                tx=obj.get_text_iface();ed=obj.get_editable_text_iface()
                if not tx or not ed:continue
                pos=tx.get_caret_offset();length=tx.get_character_count()
                if pos<0 or pos>length or tx.get_n_selections()!=0:continue
                if pos!=0 or length!=0:continue
                # Token contains only position metadata, path and application identity. No current text.
                token=hashlib.sha256(json.dumps([pid,path,role,aid,pos,length,editor,doc_url],ensure_ascii=False).encode()).hexdigest()
                matches.append((obj,ed,tx,pos,length,token))
            # Never descend into an editable field (may be a password or sensitive content).
            continue
        if editable:continue
        for i in reversed(range(min(obj.get_child_count(),250))):
            c=obj.get_child_at_index(i)
            if c:stack.append((c,path+(i,)))
    if len(matches)!=1:raise RuntimeError("Aniq fokuslangan ChatGPT matn maydoni topilmadi.")
    return A,matches[0]

def verify_xid(wid,pid):
    if not wid.isdecimal() or not str(pid).isdecimal():return False
    a=subprocess.check_output(["/usr/bin/xdotool","getactivewindow"],text=True,timeout=1).strip()
    p=subprocess.check_output(["/usr/bin/xdotool","getwindowpid",wid],text=True,timeout=1).strip()
    return a==wid and p==str(pid)

def main():
    try:
        raw=sys.stdin.read(4096);req=json.loads(raw)
        wid=str(req["wid"]);pid=int(req["pid"]);browser=req["browser"] is True
        if not verify_xid(wid,pid):raise RuntimeError()
        A,(obj,ed,tx,pos,length,token)=focused_composer(pid,browser,req.get("editor") is True)
        if not verify_xid(wid,pid):raise RuntimeError()
        if req["action"]=="probe":
            print(json.dumps({"token":token}));return
        if req["action"]!="insert" or req.get("token")!=token:raise RuntimeError()
        text=clean_text(req["text"])
        if not text or sensitive(text):raise RuntimeError()
        # Recheck same focus, caret, length. Never read old text or replace it.
        st=obj.get_state_set()
        if not st.contains(A.StateType.FOCUSED) or not st.contains(A.StateType.EDITABLE) or not st.contains(A.StateType.SHOWING):raise RuntimeError()
        if tx.get_caret_offset()!=pos or tx.get_character_count()!=length or tx.get_n_selections()!=0:raise RuntimeError()
        if not verify_xid(wid,pid):raise RuntimeError()
        ok=ed.insert_text(pos,text,len(text.encode("utf8")))
        print(json.dumps({"ok":bool(ok)}))
        if not ok:raise SystemExit(2)
    except Exception:
        # No sensitive accessibility or dictated text in error output.
        print(json.dumps({"ok":False}))
        raise SystemExit(2)
if __name__=="__main__":main()
