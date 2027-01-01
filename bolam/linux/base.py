#!/usr/bin/env python3
"""Bolam Desktop Pet — local sprite companion, no mic/network/clipboard."""
import argparse, math, os, random, sys, time, fcntl
from pathlib import Path
import gi
gi.require_version('Gtk','3.0')
gi.require_version('PangoCairo','1.0')
from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, Pango, PangoCairo
import cairo
from PIL import Image
ROOT=Path(__file__).resolve().parent
ROWS={'idle':(0,6),'right':(1,8),'left':(2,8),'wave':(3,4),'jump':(4,5),'oops':(5,8),'wait':(6,6),'think':(7,6),'review':(8,6)}
W,H=192,208
def read_atlas():
    im=Image.open(ROOT/'spritesheet.png').convert('RGBA')
    assert im.size==(1536,2288),'Unexpected atlas shape'
    out={}
    for key,(row,n) in ROWS.items():
        out[key]=[im.crop((c*W,row*H,(c+1)*W,(row+1)*H)) for c in range(n)]
        assert all(f.getchannel('A').getbbox() for f in out[key]),key
    out['look']=[im.crop((i%8*W,(9+i//8)*H,(i%8+1)*W,(10+i//8)*H)) for i in range(16)]
    assert all(f.getchannel('A').getbbox() for f in out['look'])
    return out
def clamp(n,a,b): return max(a,min(n,b))
def region_for(im,ox,oy):
    # Merge each horizontal run of nontransparent pixels. Only body catches clicks.
    reg=cairo.Region()
    aa=im.getchannel('A'); data=aa.load()
    for y in range(im.height):
        start=None
        for x in range(im.width+1):
            on=x<im.width and data[x,y]>32
            if on and start is None: start=x
            if not on and start is not None:
                reg.union(cairo.RectangleInt(ox+start,oy+y,x-start,1)); start=None
    return reg
def to_pix(im):
    b=GLib.Bytes.new(im.tobytes())
    return GdkPixbuf.Pixbuf.new_from_bytes(b,GdkPixbuf.Colorspace.RGB,True,8,im.width,im.height,im.width*4)
class Pet:
    def __init__(self, atlas, size=126, mode='wander', demo=False):
        self.atlas=atlas; self.size=size; self.mode=mode; self.lastmode='wander'; self.demo=demo
        self.canvasw=max(232,size+28); self.spriteh=round(size*H/W); self.bh=48
        self.h=self.spriteh+self.bh; self.ox=(self.canvasw-size)//2
        self.state='idle'; self.frame=0; self.lastframe=0; self.action_until=0
        self.text=''; self.text_until=0; self.last_bubble=time.monotonic()
        self.target=None; self.drag=None; self.menu_open=False; self.hidden=False; self.dir=-1
        self.cached={}; self.prep()
        self.win=Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        self.win.set_title('Bolam Desktop Pet'); self.win.set_decorated(False)
        self.win.set_keep_above(True); self.win.set_skip_taskbar_hint(True); self.win.set_skip_pager_hint(True)
        self.win.set_accept_focus(False); self.win.set_focus_on_map(False)
        self.win.set_app_paintable(True); self.win.set_resizable(False); self.win.set_default_size(self.canvasw,self.h)
        self.screen=self.win.get_screen()
        v=self.screen.get_rgba_visual()
        if v:self.win.set_visual(v)
        self.win.add_events(Gdk.EventMask.BUTTON_PRESS_MASK|Gdk.EventMask.BUTTON_RELEASE_MASK|Gdk.EventMask.POINTER_MOTION_MASK|Gdk.EventMask.ENTER_NOTIFY_MASK)
        self.win.connect('draw',self.draw); self.win.connect('button-press-event',self.press); self.win.connect('button-release-event',self.release)
        self.win.connect('motion-notify-event',self.motion); self.win.connect('destroy',Gtk.main_quit)
        self.win.connect('realize',lambda *x:self.shape())
        self.win.show_all()
        a=self.area(); self.x=a.x+a.width-self.canvasw-14;self.y=a.y+a.height-self.h-8
        self.win.move(int(self.x),int(self.y)); self.win.resize(self.canvasw,self.h)
        self.say('Salom! Men Bolam ✨',5); self.act('wave',1.2)
        self.t0=time.monotonic();self.next_move=self.t0+2.5;self.next_follow=0
        GLib.timeout_add(40,self.tick)
        if demo: GLib.timeout_add(1500,self.demo_walk)
    def prep(self):
        for k,frames in self.atlas.items():
            self.cached[k]=[]
            for frame in frames:
                im=frame.resize((self.size,self.spriteh),Image.Resampling.LANCZOS)
                self.cached[k].append((to_pix(im),region_for(im,self.ox,self.bh)))
    def area(self):
        d=Gdk.Display.get_default()
        try:
            m=d.get_monitor_at_window(self.win.get_window()) if self.win.get_window() else d.get_primary_monitor()
            if m is None:m=d.get_monitor(0)
            return m.get_workarea()
        except Exception:return Gdk.Rectangle(x=0,y=0,width=self.screen.get_width(),height=self.screen.get_height())
    def shape(self):
        w=self.win.get_window()
        if not w:return
        reg=self.cached[self.state][self.frame][1]
        w.input_shape_combine_region(reg,0,0)
        if not self.screen.is_composited():
            w.shape_combine_region(reg,0,0)
    def draw(self,w,cr):
        cr.set_operator(cairo.OPERATOR_SOURCE);cr.set_source_rgba(0,0,0,0);cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        pix,_=self.cached[self.state][self.frame]
        Gdk.cairo_set_source_pixbuf(cr,pix,self.ox,self.bh);cr.paint()
        if self.text and time.monotonic()<self.text_until and self.screen.is_composited():
            # Glass card with opaque readable foreground, never grabs input.
            x,y,bw,bh=7,5,self.canvasw-14,35;r=12
            cr.new_sub_path();cr.arc(x+bw-r,y+r,r,-math.pi/2,0);cr.arc(x+bw-r,y+bh-r,r,0,math.pi/2)
            cr.arc(x+r,y+bh-r,r,math.pi/2,math.pi);cr.arc(x+r,y+r,r,math.pi,3*math.pi/2);cr.close_path()
            cr.set_source_rgba(.043,.071,.125,.93);cr.fill_preserve();cr.set_source_rgba(.39,.91,.89,.88);cr.set_line_width(1.1);cr.stroke()
            layout=PangoCairo.create_layout(cr);layout.set_text(self.text,-1);layout.set_font_description(Pango.FontDescription('Sans 10'))
            layout.set_width((bw-13)*Pango.SCALE);layout.set_ellipsize(Pango.EllipsizeMode.END);layout.set_single_paragraph_mode(True)
            cr.set_source_rgba(.95,.97,.96,1);cr.move_to(x+7,y+9);PangoCairo.show_layout(cr,layout)
        return False
    def say(self,s,secs=4):self.text=s;self.text_until=time.monotonic()+secs;self.win.queue_draw()
    def set_state(self,s):
        if self.state!=s:self.state=s;self.frame=0;self.lastframe=0;self.shape();self.win.queue_draw()
    def act(self,s,t):self.action_until=time.monotonic()+t;self.set_state(s)
    def move(self,x,y):
        a=self.area(); self.x=clamp(x,a.x,a.x+max(0,a.width-self.canvasw));self.y=clamp(y,a.y,a.y+max(0,a.height-self.h))
        self.win.move(int(self.x),int(self.y))
    def follow_target(self):
        try:
            w=self.screen.get_active_window()
            if not w or w==self.win.get_window():return
            r=w.get_frame_extents(); a=self.area()
            if r.width<240 or r.height<100:return
            # Only geometry, never window title or contents.
            y=r.y-self.h+12
            if y<a.y+4:y=a.y+a.height-self.h-8
            self.target=(clamp(r.x+r.width-self.canvasw-18,a.x,a.x+a.width-self.canvasw),y)
        except Exception:pass
    def tick(self):
        now=time.monotonic(); dt=min(now-self.t0,.1);self.t0=now
        if self.hidden:return True
        if self.action_until and now>=self.action_until:self.action_until=0;self.set_state('idle')
        if not (self.drag or self.menu_open or self.action_until):
            a=self.area()
            if self.mode=='follow' and now>=self.next_follow:
                self.next_follow=now+2.5;self.follow_target()
            elif self.mode=='wander' and now>=self.next_move and not self.target:
                self.target=(random.randint(a.x,a.x+max(0,a.width-self.canvasw)),a.y+a.height-self.h-8)
                self.next_move=now+7
            if self.mode!='stay' and self.target:
                dx,dy=self.target[0]-self.x,self.target[1]-self.y;dist=math.hypot(dx,dy)
                if dist<=5:
                    self.target=None;self.set_state('idle');self.next_move=now+random.uniform(2,6)
                else:
                    speed=70 if self.mode=='wander' else 105
                    self.set_state('right' if dx>=0 else 'left')
                    self.move(self.x+dx/dist*min(speed*dt,dist),self.y+dy/dist*min(speed*dt,dist))
            elif self.mode=='stay' and self.state not in ('idle','look'):self.set_state('idle')
        if not (self.drag or self.menu_open or self.action_until or self.target):
            try:
                _,mx,my=Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
                dx=mx-(self.x+self.canvasw/2);dy=my-(self.y+self.bh+self.spriteh*.45)
                if 16<math.hypot(dx,dy)<210:
                    idx=int((math.degrees(math.atan2(dx,-dy))%360+11.25)//22.5)%16
                    self.set_state('look')
                    if self.frame!=idx:self.frame=idx;self.shape();self.win.queue_draw()
                elif self.state=='look':self.set_state('idle')
            except Exception:pass
        interval=.115 if self.state in ('right','left','jump') else .21
        if self.state!='look' and now-self.lastframe>=interval:
            self.lastframe=now;self.frame=(self.frame+1)%len(self.cached[self.state]);self.shape();self.win.queue_draw()
        if self.text and now>=self.text_until:self.text='';self.win.queue_draw()
        if not self.demo and now-self.last_bubble>random.uniform(50,65):
            self.last_bubble=now
            self.say(random.choice(['Ishlaringizga omad!','Men shu yerdaman.','Biroz dam oling 😊','Bugun ham zo‘r kun!']))
        return True
    def press(self,w,e):
        if e.button==3:self.show_menu(e);return True
        if e.button==1:self.drag=(e.x_root,e.y_root,self.x,self.y,False);return True
        return False
    def motion(self,w,e):
        if self.drag:
            sx,sy,x,y,moved=self.drag
            if abs(e.x_root-sx)+abs(e.y_root-sy)>5:moved=True
            self.drag=(sx,sy,x,y,moved)
            if moved:self.target=None;self.move(x+e.x_root-sx,y+e.y_root-sy);self.set_state('idle')
            return True
        return False
    def release(self,w,e):
        if e.button==1 and self.drag:
            moved=self.drag[4];self.drag=None
            if not moved:self.act('wave',1.2);self.say(random.choice(['Salom, do‘stim!','Men Bolam!','Kayfiyatingiz qanday?']))
            else:self.next_move=time.monotonic()+3
            return True
        return False
    def change_mode(self,m):
        self.mode=m;self.target=None;self.next_move=time.monotonic()+.3;self.action_until=0;self.set_state('idle')
    def show_menu(self,e):
        self.menu_open=True;menu=Gtk.Menu()
        def add(label,fn):
            it=Gtk.MenuItem(label=label);it.connect('activate',lambda *_:fn());menu.append(it)
        add('Yurib turish',lambda:self.change_mode('wander'))
        add('Faol oynaga ergashish',lambda:self.change_mode('follow'))
        add('Shu joyda turish',lambda:self.change_mode('stay'))
        add('Salomlashish',lambda:(self.act('wave',1.1),self.say('Salom!')))
        add('Sakrash',lambda:self.act('jump',.65))
        add('5 daqiqaga yashirish',self.hide)
        add('Chiqish',self.win.destroy)
        menu.connect('deactivate',lambda *_:setattr(self,'menu_open',False))
        menu.show_all();menu.popup_at_pointer(e)
    def hide(self):
        self.hidden=True;self.win.hide()
        def back():self.hidden=False;self.win.show_all();self.shape();return False
        GLib.timeout_add_seconds(300,back)
    def demo_walk(self):
        a=self.area();self.target=(max(a.x,self.x-190),self.y);self.action_until=0;self.change_mode('wander')
        self.target=(max(a.x,self.x-190),self.y);return False
def main():
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--demo',action='store_true')
    p.add_argument('--size',type=int,default=126,choices=[96,126,160]);p.add_argument('--mode',choices=['wander','follow','stay'],default='wander')
    p.add_argument('--seconds',type=int,default=0);args=p.parse_args()
    atlas=read_atlas()
    if args.self_test:
        assert sum(len(x) for x in atlas.values())==73
        assert region_for(atlas['idle'][0],0,0).num_rectangles()>0
        assert clamp(-10,0,10)==0 and clamp(20,0,10)==10
        print('PASS: 73 frames; transparency/input shape; clamp; all 9 states and 16 look poses')
        return
    lock=open(ROOT/'pet.lock','w')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:print('Bolam Desktop Pet allaqachon ishlayapti');return
    pet=Pet(atlas,args.size,args.mode,args.demo)
    if args.seconds:GLib.timeout_add_seconds(args.seconds,lambda:(pet.win.destroy(),False)[1])
    Gtk.main()
if __name__=='__main__':main()

