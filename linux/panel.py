"""Native GTK3 Marjona panel, lazy audio and one explicit microphone switch."""
import queue,threading,time
from pathlib import Path
import gi
gi.require_version("Gtk","3.0")
gi.require_version("Gdk","3.0")
from gi.repository import Gtk,Gdk,GLib,Pango
HERE=Path(__file__).resolve().parent

def style(w,*names):
    for name in names:w.get_style_context().add_class(name)
    return w

def col(gap=0):return Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=gap)
def row(gap=0):return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,spacing=gap)
def add(box,item,expand=False):
    box.pack_start(item,expand,expand,0)
    return item
def label(text,klass="",wrap=False):
    l=Gtk.Label(label=text,xalign=0)
    if klass:style(l,klass)
    if wrap:
        l.set_line_wrap(True);l.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
        l.set_max_width_chars(52)
    return l
def btn(name,icon,klass=""):
    b=Gtk.Button.new_with_label(name)
    b.set_always_show_image(True)
    if icon:b.set_image(Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.BUTTON))
    if klass:style(b,klass)
    b.set_can_default(False)
    b.set_focus_on_click(False)
    return b

class Panel:
    def __init__(self,path,listener,demo):
        self.path=path;self.factory=listener;self.demo=demo
        self.q=queue.Queue();self.listener=None;self.worker=None
        self.closing=False;self.stopping=False;self.approval=None;self.page="home"
        self.state="off";self.countdown=0;self.polling=False
        self.skin=None
        settings=Gtk.Settings.get_default()
        settings.connect("notify::gtk-theme-name",self.palette)
        self.palette(settings)
        self.win=w=style(Gtk.Window(title="Marjona Assistant"),"marjona")
        w.set_icon_from_file(str(HERE/"marjona.svg"))
        w.set_default_size(630,438);w.set_position(Gtk.WindowPosition.NONE);w.move(18,40)
        w.connect("delete-event",self.close)
        w.connect("window-state-event",self.on_state)
        w.connect("key-press-event",self.key)
        hb=style(Gtk.HeaderBar(),"voice-header")
        hb.set_title("Marjona Assistant");hb.set_show_close_button(True)
        badge=row(10)
        add(badge,Gtk.Image.new_from_file(str(HERE/"marjona.svg")))
        add(badge,label("Marjona","brand"));add(badge,label("VOICE  0.3.1","edition"))
        hb.pack_start(badge)
        hb.set_custom_title(Gtk.Label(label=""))
        self.help=btn("Buyruqlar","view-list-symbolic","flat")
        self.help.connect("clicked",self.toggle_help);hb.pack_end(self.help)
        w.set_titlebar(hb)
        main=col(15);main.set_border_width(22);w.add(main)
        top=add(main,row(10))
        self.light=add(top,label("●   O‘CHIQ","pilot"))
        add(top,label("O‘zbekcha","muted"))
        add(top,Gtk.Box(),True);add(top,Gtk.Image.new_from_icon_name("channel-secure-symbolic",Gtk.IconSize.MENU))
        add(top,label("Mahalliy tanish","muted"))
        self.stack=add(main,Gtk.Stack(),True)
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self.stack.set_transition_duration(150)
        home=col(14);self.stack.add_named(home,"home")
        hero=add(home,style(col(9),"signal-card"));heading=add(hero,row(8))
        self.mode=add(heading,label("Mikrofon o‘chiq","headline"),True)
        self.timeleft=add(heading,label("","countdown"))
        self.status=add(hero,label("«Mikrofonni yoqish»ni bosing. «Tinglayapman» yozuvi chiqqach, buyruq ayting.","status",True))
        self.status.set_lines(3)
        self.bar=add(hero,style(Gtk.ProgressBar(),"vu"));self.bar.set_fraction(0)
        self.signal=add(hero,label("Hozir ovoz olinmayapti.","signal-note",True))
        self.stream=add(hero,label("","muted",True))
        self.details=add(home,Gtk.Stack(),True);self.details.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        idle=col(6);self.details.add_named(idle,"tips")
        self.caption=add(idle,label("BIRINCHI BUYRUQ","eyebrow"))
        self.heard=add(idle,label("«Yordamchi, kalkulyatorni och»","quote",True))
        self.foot=add(idle,label("«Yordamchi tingla» deyish shart emas.","muted",True))
        self.preview=label("","review",True)
        self.preview.set_yalign(0)
        scroller=Gtk.ScrolledWindow();scroller.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        scroller.set_min_content_height(89);scroller.add(self.preview)
        self.details.add_named(scroller,"preview")
        how=col(8);self.stack.add_named(how,"guide")
        add(how,label("«Yordamchi» deb boshlang","guide-title"))
        help_scroll=add(how,Gtk.ScrolledWindow(),True)
        help_scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        guide=col(10);help_scroll.add(guide)
        from voicecore import PHRASES,LABEL
        for title,content in (
          ("Tinglash","Bir marta yoqing. «Yordamchi, meni eshityapsanmi?» deb sinang. «Yordamchi uxla» kutadi, mikrofon ochiq qoladi. «Yordamchi to‘xta» uni o‘chiradi."),
          ("Yozish","«Yangi diktovka»ni bosing yoki «Yordamchi, muharrir och keyin matn yoz» deng. Amalni tasdiqlang va gapiring. «Yordamchi vergul», «Yordamchi oxirgi so‘zni o‘chir» yoki «Yordamchi tamom». Qoralamani o‘qib, tugma bilan tasdiqlang."),
          ("Qaytarish","«Yordamchi, ovozni oshir» → «Yordamchi, yana». 20 soniya ichida takrorlash mumkin. «Uni yop» avvalgi oyna o‘zgarmagan bo‘lsa tasdiq so‘raydi."),
          ("Xavfsizlik","Noaniq buyruq yoki ikki amal uchun tugmada tasdiq so‘raladi. Ovoz va qoralama saqlanmaydi. Parol yoki kod aytmang. Google qidiruviga faqat tekshirib tasdiqlagan so‘rovingiz chiqadi. Xabar yuborilmaydi.")):
            add(guide,label(title,"eyebrow"));add(guide,label(content,"status",True))
        add(guide,label("BUYRUQLAR","eyebrow"))
        for key,phrases in PHRASES.items():
            if key=="confirm":continue
            add(guide,label(LABEL.get(key,key)+"   ·   "+phrases[0],"muted",True))
        buttons=add(main,row(9))
        self.power=add(buttons,btn("Mikrofonni yoqish","audio-input-microphone-symbolic","power"),True)
        self.power.connect("clicked",self.power_click)
        self.test=add(buttons,btn("Mikrofonsiz sinov","media-playback-start-symbolic","secondary"))
        self.test.connect("clicked",self.try_demo)
        self.newdraft=add(buttons,btn("Yangi diktovka","document-new-symbolic","secondary"))
        self.newdraft.connect("clicked",lambda *_:self.command("new-dictation"))
        self.retry=add(buttons,btn("Qayta aytish",None,"secondary"))
        self.retry.connect("clicked",self.retry_draft)
        self.finish=add(buttons,btn("Matn tayyor","emblem-ok-symbolic","secondary"))
        self.finish.connect("clicked",lambda *_:self.command("finish"))
        self.cancel=add(buttons,btn("Bekor qilish","edit-undo-symbolic","secondary"))
        self.cancel.connect("clicked",lambda *_:self.command("cancel"))
        self.accept=add(buttons,btn("Tasdiqlash","emblem-ok-symbolic","approve"))
        self.accept.connect("clicked",self.approve)
        w.show_all();self.refresh("off");w.resize(630,438)

    def palette(self,settings,*_):
        theme=(settings.get_property("gtk-theme-name") or "").lower()
        light="light" in theme or (theme.startswith(("mint-y","adwaita")) and "dark" not in theme and not settings.get_property("gtk-application-prefer-dark-theme"))
        css=Gtk.CssProvider()
        css.load_from_path(str(HERE/("marjona-light.css" if light else "marjona.css")))
        screen=Gdk.Screen.get_default()
        if self.skin:Gtk.StyleContext.remove_provider_for_screen(screen,self.skin)
        self.skin=css
        Gtk.StyleContext.add_provider_for_screen(screen,css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION+5)
    def toggle_help(self,*_):
        self.page="home" if self.page=="guide" else "guide"
        self.stack.set_visible_child_name(self.page)
        self.help.set_label("Qaytish" if self.page=="guide" else "Buyruqlar")
    def back(self):
        if self.page=="guide":self.toggle_help()
    def refresh(self,state):
        self.state=state
        armed=state not in ("off","demo")
        self.win.set_keep_above(armed and state!="loading")
        self.win.set_accept_focus(state not in ("pending","dictation"))
        if state in ("dictation","pending"):self.back()
        self.help.set_sensitive(state not in ("pending","dictation"))
        self.details.set_visible_child_name("preview" if state in ("dictation","pending") else "tips")
        self.power.set_label("Mikrofonni o‘chirish" if armed else "Mikrofonni yoqish")
        self.power.set_sensitive(not self.stopping and state!="demo")
        self.power.get_style_context().remove_class("on")
        if armed:self.power.get_style_context().add_class("on")
        self.power.set_image(Gtk.Image.new_from_icon_name("microphone-sensitivity-muted-symbolic" if armed else "audio-input-microphone-symbolic",Gtk.IconSize.BUTTON))
        self.test.set_visible(not armed);self.test.set_sensitive(state!="demo")
        self.newdraft.set_visible(state=="ready");self.retry.set_visible(False)
        self.finish.set_visible(state=="dictation");self.cancel.set_visible(state in ("dictation","pending"))
        self.accept.set_visible(state=="pending");self.accept.set_sensitive(state=="pending" and self.approval is not None)
        lit=armed and state not in ("loading","opening","stopped")
        self.stream.set_visible(lit)
        if not lit:self.stream.set_text("")
        self.light.set_label("●   YOQILGAN" if lit else ("●   ULANMOQDA" if state in ("opening","loading") else "●   O‘CHIQ"))
        self.light.get_style_context().remove_class("lit")
        if lit:self.light.get_style_context().add_class("lit")
        if not lit:self.bar.set_fraction(0);self.signal.set_label("Hozir ovoz olinmayapti.")
        if state!="pending":self.timeleft.set_label("")
        if state=="sleep":self.caption.set_text("QAYTA FAOLLASHTIRISH");self.heard.set_text("«Yordamchi tingla»")
        if state=="off":
            self.preview.set_text("");self.signal.get_style_context().remove_class("warn")
            self.foot.set_text("Tinglash faqat tugmani bosganingizda boshlanadi.")
    def watch(self,fn):
        self.worker=threading.Thread(target=fn,daemon=True);self.worker.start()
        if not self.polling:self.polling=True;GLib.timeout_add(90,self.poll)
    def command(self,cmd):
        if self.listener and not self.stopping:self.listener.control.put(cmd)
    def retry_draft(self,*_):
        if self.state=="pending" and self.approval is not None:
            self.accept.set_sensitive(False);self.retry.set_sensitive(False)
            self.command(("retry",self.approval))
    def approve(self,*_):
        if self.state=="pending" and self.approval is not None:
            self.accept.set_sensitive(False);self.retry.set_sensitive(False);self.command(("approve",self.approval))
    def power_click(self,*_):
        if self.listener:
            self.stop();return
        if self.worker and self.worker.is_alive():return
        self.back();self.stopping=False;self.refresh("loading")
        self.mode.set_text("Model yuklanmoqda…");self.status.set_text("Mikrofon tayyor bo‘lganda «Tinglayapman» yozuvi chiqadi.")
        self.caption.set_text("BIRINCHI BUYRUQ");self.heard.set_text("«Yordamchi, kalkulyatorni och»")
        self.foot.set_text("«Yordamchi to‘xta» mikrofonni o‘chiradi.")
        self.listener=self.factory(self.path,self.q);self.watch(self.listener.run)
    def try_demo(self,*_):
        if self.worker and self.worker.is_alive():return
        self.back();self.refresh("demo");self.mode.set_text("Mahalliy sinov")
        self.status.set_text("Sun’iy o‘zbekcha namunani tekshiryapman. Mikrofon o‘chiq.")
        def run():
            try:ok=self.demo(self.path)
            except Exception:ok=False
            self.q.put(("demo",ok))
        self.watch(run)
    def stop(self):
        if self.listener:
            self.stopping=True;self.listener.stop();self.power.set_sensitive(False)
            self.mode.set_text("Mikrofon o‘chirilmoqda…");self.preview.set_text("");self.accept.set_sensitive(False)
    def on_state(self,w,e):
        if e.new_window_state&Gdk.WindowState.ICONIFIED:self.stop()
        return False
    def key(self,w,e):
        if e.keyval==Gdk.KEY_Escape:
            if self.page=="guide":self.back()
            elif self.state in ("dictation","pending"):self.command("cancel")
            else:self.stop()
            return True
        return False
    def close(self,*_):
        self.closing=True;self.stop()
        if not self.worker or not self.worker.is_alive():Gtk.main_quit()
        return True
    def poll(self):
        while True:
            try:k,v=self.q.get_nowait()
            except queue.Empty:break
            if self.stopping and k!="stopped":continue
            if k=="mode":self.mode.set_text(v)
            elif k=="status":self.status.set_text(v)
            elif k=="level":
                self.bar.set_fraction(v[0]);self.signal.set_text(v[1])
                ctx=self.signal.get_style_context();ctx.remove_class("warn")
                if v[1].startswith(("Ovoz juda","Signal past")):ctx.add_class("warn")
            elif k=="heard":
                self.caption.set_text("OXIRGI BUYRUQ");self.heard.set_text(v)
            elif k=="stream":
                self.stream.set_text("16 kHz  ·  %.1f s  ·  Kechikkan bloklar  %d"%(v["blocks"]/8,v["late"]))
            elif k=="score":self.caption.set_text("OXIRGI BUYRUQ  ·  MODEL BAHOSI  %d%%"%v)
            elif k=="preview":self.preview.set_text(v)
            elif k=="state":self.refresh(v)
            elif k=="retryable":
                self.retry.set_visible(bool(v) and self.state=="pending");self.retry.set_sensitive(bool(v))
            elif k=="approval":
                self.approval=v;self.accept.set_sensitive(v is not None)
                if v is not None:self.countdown=time.monotonic()+25
            elif k=="demo":
                self.refresh("off");self.mode.set_text("Mikrofon o‘chiq")
                self.caption.set_text("MIKROFONSIZ SINOV");self.heard.set_text("Kalkulyator tanildi" if v else "Buyruq tanilmadi")
                self.foot.set_text("Sun’iy ovoz ishlatildi. Ilova ochilmadi.")
                self.status.set_text("Jonli buyruq uchun «Mikrofonni yoqish»ni bosing." if v else "Mahalliy model yoki sinov faylini tekshiring.")
            elif k=="stopped":
                if self.stopping:self.status.set_text("Tinglash to‘xtadi. Qayta yoqish uchun pastdagi tugmani bosing.")
                self.listener=None;self.stopping=False;self.approval=None
                self.refresh("off");self.mode.set_text(v)
        if self.state=="pending":self.timeleft.set_text(str(max(0,int(self.countdown-time.monotonic()+.99)))+" s")
        if (not self.worker or not self.worker.is_alive()) and self.q.empty():
            self.polling=False
            if self.closing:Gtk.main_quit()
            return False
        return True

def show(path,listener,demo):
    GLib.set_prgname("marjona-assistant");GLib.set_application_name("Marjona Assistant")
    panel=Panel(path,listener,demo)
    Gtk.main()
