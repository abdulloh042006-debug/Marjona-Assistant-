#!/usr/bin/env python3
"""Bolam Desktop Pet 1.0 — X11 physics and window perching."""
import argparse, math, random, time, os, fcntl, subprocess, json
from pathlib import Path
from collections import deque
import voice_request as gapiring_voice
from mood import Mood, read_bridge
from PIL import Image, ImageOps
from base import Pet, read_atlas, clamp, region_for, Gtk, Gdk, GLib
ROOT=Path(__file__).resolve().parent
BUBBLES={
'hello':['Salom, do‘stim!','Qalaysiz?','Bugun ham birgamiz.','Yana uchrashdik!','Men shu yerdaman.','Xush kelibsiz!','Sizni ko‘rganimdan xursandman.','Ishlaringizga omad!'],
'walk':['Biroz sayr qilay.','Bu yerda joy ko‘p ekan.','Men ham yurib turay.','Yo‘lga tushdim!','Qayoqqa boramiz?','Bir, ikki, uch!','Qiziq joy ekan.','Sokin yurish yoqimli.'],
'climb':['Tepaga!','Balandga chiqamiz!','Mana, yetib keldim.','Qani, yana ozgina!','Oynaning usti zo‘r ekan.','Tirmashishni yaxshi bilaman.','Ushlab oldim!','Bir qadam qoldi!'],
'sit':['Shu yerda dam olay.','Qulay joy topdim.','Oyna ustida o‘tiraman.','Bir nafas dam.','Ishingizga halaqit bermayman.','Jim turish ham yaxshi.','Choy ichsak-chi?','Kichik tanaffus.'],
'jump':['Hop!','Ana sakrash!','Bir sakrab olay.','Yuqoriga!','Qani uchamiz!','Yengil qo‘ndim.','Yana!','O‘zimga ishonaman.'],
'fling':['Voy, uchyapman!','Ushla meni!','Qayerga uchdim?','Tezlik zo‘r!','E-e, ehtiyot!','Qaytaman!','Mana men!','Yana shu yerdaman.'],
'click':['Hehe!','Men Bolam!','Assalom 😊','Nima gap?','Yaxshi kayfiyat!','Yoningizdaman.','Rahmat!','Tabassum qiling.'],
'voice':['Yordamchi tayyor.','Ovozli yordamchini ochdim.','Mikrofonni o‘zingiz yoqing.','Buyruq berishingiz mumkin.','Sizni tinglashga tayyor.','Gapni boshlashdan oldin tinglashni yoqing.'],
'idle':['Ishlaringizga omad!','Biroz dam olish ham kerak.','Bugun yaxshi kun.','Men siz bilanman.','O‘zingizga ishoning.','Bitta ishni oxirigacha!','Chiroyli ekran ekan.','Yangi g‘oya bormi?','Sizga omad!','Xotirjam ishlaymiz.']}
def extra_atlas():
    a=read_atlas()
    im=Image.open(ROOT/'extras.png').convert('RGBA')
    assert im.size==(768,416)
    a['climb_right']=[im.crop((x*192,0,(x+1)*192,208)) for x in range(4)]
    a['climb_left']=[ImageOps.mirror(f) for f in a['climb_right']]
    a['sit']=[im.crop((x*192,208,(x+1)*192,416)) for x in range(4)]
    assert all(f.getchannel('A').getbbox() for k in ('climb_right','climb_left','sit') for f in a[k])
    return a
def velocity(points):
    if len(points)<2:return 0,0
    last=points[-1];first=next((p for p in points if last[0]-p[0]<=.15),points[0])
    dt=last[0]-first[0]
    if dt<.015:return 0,0
    return clamp((last[1]-first[1])/dt,-1600,1600),clamp((last[2]-first[2])/dt,-1600,1600)
def speed_step(x,y,tx,ty,speed,dt):
    dx,dy=tx-x,ty-y;d=math.hypot(dx,dy)
    if d<max(3,speed*dt):return tx,ty,True
    return x+dx/d*speed*dt,y+dy/d*speed*dt,False
class Adventure(Pet):
    def __init__(self,atlas,size,demo=False):
        self.phase='ground';self.site=None;self.site_side='right';self.local_x=0
        self.next_event=time.monotonic()+4;self.until=0;self.ball=None;self.reentry=None
        self.drag_points=deque(maxlen=12);self.demo2=demo;self.trace=[]
        self.voice_id='marjona-voice-v03';self.last_click=0;self.mood=Mood();self.bridge_enabled=True;self.bridge_last="";self.bridge_check=0;self.gapiring_enabled=False
        super().__init__(atlas,size,'wander',False)
        self.mode='adventure';self.win.set_title('Bolam Desktop Pet 1.0')
        self.next_event=time.monotonic()+3
        self.trace_event('start')
        if demo:GLib.timeout_add(1700,self.demo_start)
    @property
    def stand_foot(self):return self.bh+round(194*self.size/192)
    @property
    def seat(self):return self.bh+round(141*self.size/192)
    @property
    def hand_r(self):return self.ox+round(181*self.size/192)
    @property
    def hand_l(self):return self.ox+round(11*self.size/192)
    def trace_event(self,event):
        self.trace.append(event)
        if self.demo2:print(f'{event}: {self.x:.0f},{self.y:.0f}',flush=True)
    def say_kind(self,k,secs=3.5):
        self.say(self.mood.pick(k,BUBBLES.get(k,BUBBLES['idle'])),secs)
        phrase={'hello':'hello','click':'hello','fling':'grumpy','jump':'play','sit':'focus','return':'return'}.get(k)
        if self.gapiring_enabled and phrase:
            gapiring_voice.request(phrase)
    def toggle_gapiring(self):
        self.gapiring_enabled=not self.gapiring_enabled
        if not self.gapiring_enabled:gapiring_voice.stop()
        self.say('Gapiring f1 yoqildi. Ovoz sinovini bosing.' if self.gapiring_enabled else 'Pet ovozi o‘chirildi.')
    def gapiring_demo(self):
        if self.gapiring_enabled:gapiring_voice.request('hello')
        else:self.say('Avval Gapiring f1 ovozini yoqing.')
    def gapiring_dynamic(self):
        if not self.gapiring_enabled:self.say('Avval Gapiring f1 ovozini yoqing.');return
        model=os.environ.get('GAPIRING_MODEL_ROOT','');python=os.environ.get('GAPIRING_PYTHON','')
        if not model or not python:self.say('Gapiring model yo‘li sozlanmagan.');return
        dialog=Gtk.Dialog(title='Gapiring f1: yangi matn',transient_for=self.win,flags=0)
        dialog.add_buttons('Bekor qilish',Gtk.ResponseType.CANCEL,'Ayting',Gtk.ResponseType.OK)
        entry=Gtk.Entry();entry.set_max_length(140);dialog.get_content_area().add(entry);dialog.show_all()
        result=dialog.run();text=entry.get_text();dialog.destroy()
        if result==Gtk.ResponseType.OK:
            ok=gapiring_voice.request_text(text,model,python,explicitly_requested=True)
            self.say('Gapiring f1 tayyorlanmoqda.' if ok else 'Model band, matn yoki RAM talabga mos emas.')
    def raw_move(self,x,y):
        self.x=x;self.y=y;self.win.move(int(x),int(y))
    def floor(self):a=self.area();return a.y+a.height-self.stand_foot-4
    def active_site(self):
        try:
            w=self.screen.get_active_window()
            if not w or w==self.win.get_window() or w.is_destroyed():return None
            r=w.get_frame_extents();a=self.area()
            if r.width<220 or r.height<100 or r.y<a.y+self.seat+12:return None
            if r.x<a.x or r.x+r.width>a.x+a.width+20:return None
            return w
        except Exception:return None
    def rect(self):
        try:
            if self.site and not self.site.is_destroyed():
                r=self.site.get_frame_extents()
                if r.width>180 and r.height>60:return r
        except Exception:pass
        return None
    def set_phase(self,p):
        self.phase=p;self.target=None;self.trace_event(p)
    def ground(self,delay=3):
        self.site=None;self.ball=None;self.reentry=None;self.set_phase('ground')
        self.action_until=0;self.set_state('idle');self.next_event=time.monotonic()+delay
    def begin_ground(self):
        a=self.area();self.target=(random.uniform(a.x,a.x+max(0,a.width-self.canvasw)),self.floor())
    def begin_climb(self,site=None,side=None):
        self.site=site; a=self.area();r=self.rect()
        if r:
            self.site_side=side or ('right' if r.x-a.x>=a.x+a.width-(r.x+r.width) else 'left')
            # right means grip an edge to the sprite's right (left of window)
            x=r.x-self.hand_r if self.site_side=='right' else r.x+r.width-self.hand_l
            y=min(self.floor(),r.y+r.height-self.stand_foot)
        else:
            self.site=None;self.site_side=side or random.choice(['left','right'])
            x=a.x+a.width-self.hand_r if self.site_side=='right' else a.x-self.hand_l
            y=self.floor()
        self.set_phase('approach');self.target=(x,y);self.say_kind('climb')
    def climb_target(self):
        a=self.area();r=self.rect()
        if self.site and not r:return None
        if r:
            return (r.x-self.hand_r if self.site_side=='right' else r.x+r.width-self.hand_l,r.y-self.stand_foot+4)
        return (a.x+a.width-self.hand_r if self.site_side=='right' else a.x-self.hand_l,a.y+5)
    def begin_sit(self,now):
        r=self.rect()
        if self.site and r:
            self.local_x=clamp(self.x-r.x,4,max(4,r.width-self.canvasw-4))
            self.raw_move(r.x+self.local_x,r.y-self.seat+5)
        else:
            a=self.area();self.raw_move(clamp(self.x,a.x,a.x+a.width-self.canvasw),a.y+a.height-self.seat-1)
        self.set_phase('sit');self.set_state('sit');self.until=now+random.uniform(5,10);self.say_kind('sit')
    def launch_ball(self,vx,vy,reason='fling'):
        self.site=None;self.set_phase('ball');self.action_until=0;self.set_state('jump')
        self.ball=[vx,vy,time.monotonic()];self.say_kind('fling' if reason=='fling' else 'jump',2)
    def schedule_reentry(self,side,now):
        self.set_phase('hidden');self.win.hide();self.reentry=(side,now+.55);self.ball=None
    def enter(self,side,now):
        a=self.area();self.win.show_all();self.shape();self.set_phase('ball');self.set_state('jump')
        if side=='left':
            self.raw_move(a.x-self.canvasw*.65,a.y+max(30,a.height*.35));vx,vy=450,-70
        elif side=='right':
            self.raw_move(a.x+a.width-self.canvasw*.35,a.y+max(30,a.height*.32));vx,vy=-450,-60
        else:
            self.raw_move(clamp(self.x,a.x+10,a.x+a.width-self.canvasw-10),a.y-self.h*.7);vx,vy=0,80
        self.ball=[vx,vy,now];self.reentry=None;self.say_kind('return')
    def move_to(self,tx,ty,dt,speed=105):
        x,y,done=speed_step(self.x,self.y,tx,ty,speed,dt);self.raw_move(x,y);return done
    def advance_behavior(self,now,dt):
        a=self.area();r=self.rect()
        if self.phase=='hidden':
            if self.reentry and now>=self.reentry[1]:self.enter(self.reentry[0],now)
            return
        if self.hidden or self.menu_open or self.drag:return
        if self.phase=='ball':
            vx,vy,t=self.ball;vy+=850*dt;vx*=.994; self.ball[:2]=vx,vy
            self.raw_move(self.x+vx*dt,self.y+vy*dt)
            if self.x+self.canvasw<a.x-12:self.schedule_reentry('right',now);return
            if self.x>a.x+a.width+12:self.schedule_reentry('left',now);return
            if self.y+self.h<a.y-12:self.schedule_reentry('top',now);return
            if self.y>=self.floor() and vy>0:
                self.raw_move(clamp(self.x,a.x,a.x+a.width-self.canvasw),self.floor());self.ground(2)
            return
        if self.phase=='approach':
            if self.site and not r:self.ground();return
            tx,ty=self.target;self.set_state('right' if tx>=self.x else 'left')
            if self.move_to(tx,ty,dt,110):
                self.set_phase('climb');self.set_state('climb_'+self.site_side)
            return
        if self.phase=='climb':
            dest=self.climb_target()
            if not dest:self.ground();return
            self.set_state('climb_'+self.site_side)
            if self.move_to(*dest,dt,82):
                if r:
                    self.set_phase('ledge');self.local_x=clamp(r.width*.45,3,max(3,r.width-self.canvasw-4))
                else:
                    self.set_phase('screen_top');self.until=now+1.5
                    self.act('wave',1.1)
            return
        if self.phase=='ledge':
            if not r:self.launch_ball(40,0,'jump');return
            tx=r.x+self.local_x;ty=r.y-self.stand_foot+4;self.set_state('right' if tx>=self.x else 'left')
            if self.move_to(tx,ty,dt,135):self.begin_sit(now)
            return
        if self.phase=='sit':
            if self.site:
                if not r:self.launch_ball(50,0,'jump');return
                self.local_x=clamp(self.local_x,0,max(0,r.width-self.canvasw))
                self.raw_move(r.x+self.local_x,r.y-self.seat+5)
            if now>=self.until:self.launch_ball(random.choice([-1,1])*random.uniform(90,180),-210,'jump')
            return
        if self.phase=='screen_top':
            if now>=self.until:self.launch_ball(-180 if self.site_side=='right' else 180,45,'jump')
            return
        if self.action_until and now<self.action_until:return
        if self.mode=='stay':return
        if self.target:
            tx,ty=self.target;self.set_state('right' if tx>=self.x else 'left')
            if self.move_to(tx,ty,dt,90):
                self.target=None;self.set_state('idle');self.next_event=now+random.uniform(2.5,5)
        elif now>=self.next_event:
            self.next_event=now+4
            if self.mode=='wander':self.begin_ground();return
            if self.mode=='follow':
                w=self.active_site()
                if w:self.begin_climb(w)
                else:self.begin_ground()
                return
            choice=random.choices(['walk','window','screen','jump','sit'],[30,35,20,10,5])[0]
            if choice=='window':
                w=self.active_site()
                if w:self.begin_climb(w)
                else:self.begin_climb()
            elif choice=='screen':self.begin_climb()
            elif choice=='jump':self.launch_ball(random.choice([-1,1])*130,-320,'jump')
            elif choice=='sit':self.begin_sit(now)
            else:self.begin_ground()
    def tick(self):
        now=time.monotonic();dt=min(now-self.t0,.09);self.t0=now
        if self.action_until and now>=self.action_until:
            self.action_until=0
            if self.phase=='ground':self.set_state('idle')
        if self.bridge_enabled and now-self.bridge_check>=1:
            self.bridge_check=now
            event=read_bridge(Path.home()/'.bolam-bridge/event.json',self.bridge_last)
            if event:self.bridge_last=event['id'];self.say(event['text'],4)
        self.advance_behavior(now,dt)
        if self.hidden or self.phase=='hidden':return True
        if self.phase=='ground' and not(self.drag or self.menu_open or self.action_until or self.target):
            try:
                _,mx,my=Gdk.Display.get_default().get_default_seat().get_pointer().get_position()
                dx=mx-(self.x+self.canvasw/2);dy=my-(self.y+self.bh+self.spriteh*.45)
                if 16<math.hypot(dx,dy)<210:
                    idx=int((math.degrees(math.atan2(dx,-dy))%360+11.25)//22.5)%16
                    self.set_state('look')
                    if self.frame!=idx:self.frame=idx;self.shape();self.win.queue_draw()
                elif self.state=='look':self.set_state('idle')
            except Exception:pass
        interval=.11 if self.state in ('right','left','jump','climb_left','climb_right') else .45 if self.state=='sit' else .21
        if self.state!='look' and now-self.lastframe>=interval:
            self.lastframe=now;self.frame=(self.frame+1)%len(self.cached[self.state]);self.shape();self.win.queue_draw()
        if self.text and now>=self.text_until:self.text='';self.win.queue_draw()
        if not self.demo2 and now-self.last_bubble>60:
            self.last_bubble=now;self.say_kind('idle')
        return True
    def press(self,w,e):
        if e.button==3:self.show_menu(e);return True
        if e.button==1:
            self.drag=(e.x_root,e.y_root,self.x,self.y,False);self.drag_points.clear()
            self.drag_points.append((time.monotonic(),e.x_root,e.y_root));self.ball=None;self.site=None;self.set_phase('ground')
            return True
        return False
    def motion(self,w,e):
        if self.drag:
            sx,sy,x,y,moved=self.drag
            if abs(e.x_root-sx)+abs(e.y_root-sy)>5:moved=True
            self.drag=(sx,sy,x,y,moved);self.drag_points.append((time.monotonic(),e.x_root,e.y_root))
            if moved:self.raw_move(x+e.x_root-sx,y+e.y_root-sy);self.set_state('jump')
            return True
        return False
    def release(self,w,e):
        if e.button!=1 or not self.drag:return False
        moved=self.drag[4];self.drag=None;now=time.monotonic()
        self.drag_points.append((now,e.x_root,e.y_root));vx,vy=velocity(self.drag_points)
        if moved and math.hypot(vx,vy)>300:
            self.launch_ball(vx,vy)
            if random.random()<.35:self.say_kind('grumpy',3.5)
        elif moved:
            if self.y<self.floor()-8:self.launch_ball(vx*.25,0,'jump')
            else:
                a=self.area();self.raw_move(clamp(self.x,a.x,a.x+a.width-self.canvasw),self.floor());self.ground(2)
        elif now-self.last_click<.4:self.open_voice();self.last_click=0
        else:self.last_click=now;self.act('wave',1.1);self.say_kind('click')
        return True
    def open_voice(self):
        self.open_jarvis()
    def set_mood(self,mode):
        self.mood.mode=mode
        self.say({'friendly':'Mayli, erkatoy bo‘laman!','playful':'Hazilga tayyor bo‘ling!','roast':'Dag‘al hazil faqat shu rejimda yoqildi.'}[mode],5)
    def open_vocabulary(self):
        try:
            path=self.mood.prepare_vocabulary()
            subprocess.Popen(['xdg-open',str(path)],close_fds=True,start_new_session=True)
            self.say('Har qatorda bitta hazil yozing. Saqlab, sinab ko‘ring.',5)
        except Exception:self.say('Lug‘atni ochib bo‘lmadi.')
    def toggle_bridge(self):
        self.bridge_enabled=not self.bridge_enabled
        self.say('JARVIS bridge yoqildi' if self.bridge_enabled else 'JARVIS bridge o‘chirildi',5)
    def edit_jarvis(self):
        p=self.mood.root/'jarvis-path.txt'
        try:
            p.parent.mkdir(parents=True,exist_ok=True)
            if not p.exists():p.write_text('# JARVIS ishga tushadigan mutlaq fayl yo‘li, bitta satrda\n',encoding='utf-8')
            subprocess.Popen(['xdg-open',str(p)],close_fds=True,start_new_session=True)
        except OSError:self.say('Sozlama fayli ochilmadi.')
    def open_jarvis(self):
        try:
            p=self.mood.root/'jarvis-path.txt'
            if p.stat().st_size>2048:raise ValueError
            path=Path(p.read_text(encoding='utf-8').strip())
            if not path.is_absolute() or not path.is_file() or not os.access(path,os.X_OK):raise ValueError
            subprocess.Popen([str(path)],close_fds=True,start_new_session=True)
            self.say('JARVIS ochildi.')
        except (OSError,ValueError):self.say('JARVIS yo‘lini menyudan sozlang.')
    def choose(self,m):
        self.mode=m;self.ground(.4)
    def sit_manual(self):
        self.site=self.active_site();self.begin_sit(time.monotonic())
    def show_menu(self,e):
        self.menu_open=True;menu=Gtk.Menu()
        def add(label,fn):
            it=Gtk.MenuItem(label=label);it.connect('activate',lambda *_:fn());menu.append(it)
        add('Ovozli yordamchini ochish',self.open_voice)
        menu.append(Gtk.SeparatorMenuItem())
        add('Erkatoy / odatiy',lambda:self.set_mood('friendly'))
        add('Sho‘x / hazilkash',lambda:self.set_mood('playful'))
        add('Jahldor / dag‘al hazil (ixtiyoriy)',lambda:self.set_mood('roast'))
        add('Lug‘at faylini ochish',self.open_vocabulary)
        add('JARVIS bridge: yoqish/o‘chirish',self.toggle_bridge)
        add('JARVIS yo‘lini sozlash',self.edit_jarvis)
        add('JARVIS’ni ochish',self.open_jarvis)
        add('Gapiring f1: pet ovozi yoqish/o‘chirish',self.toggle_gapiring)
        add('Gapiring f1: ovoz sinovi',self.gapiring_demo)
        add('Gapiring f1: yangi matn',self.gapiring_dynamic)
        menu.append(Gtk.SeparatorMenuItem())
        add('Avtomatik sarguzasht',lambda:self.choose('adventure'))
        add('Ekran bo‘ylab yurish',lambda:self.choose('wander'))
        add('Oynaga ergashish va ustiga chiqish',lambda:self.choose('follow'))
        add('Chetga tirmashish',lambda:self.begin_climb())
        add('Oyna ustiga o‘tirish',self.sit_manual)
        add('Joyida turish',lambda:self.choose('stay'))
        add('Sakrash',lambda:self.launch_ball(0,-410,'jump'))
        add('Salomlashish',lambda:(self.ground(3),self.act('wave',1.1),self.say_kind('hello')))
        add('5 daqiqaga yashirish',self.hide)
        add('Chiqish',self.win.destroy)
        menu.connect('deactivate',lambda *_:setattr(self,'menu_open',False));menu.show_all();menu.popup_at_pointer(e)
    def demo_start(self):
        # Only test-created fixture, not any primary user window.
        self.fixture=Gtk.Window(title='Bolam Pet 1.0 QA fixture')
        self.fixture.set_default_size(430,180);self.fixture.set_accept_focus(False);self.fixture.set_focus_on_map(False)
        self.fixture.add(Gtk.Label(label='Bolam V1: oyna usti va siljish sinovi'))
        self.fixture.show_all();a=self.area();self.fixture.move(a.x+int(a.width*.38),a.y+int(a.height*.42))
        self.raw_move(a.x+int(a.width*.38)-self.hand_r,self.floor());self.site=self.fixture.get_window()
        self.begin_climb(self.site,'right')
        GLib.timeout_add_seconds(9,self.demo_move);return False
    def demo_move(self):
        if self.phase!='sit': self.until=time.monotonic()+6
        before=(int(self.x),int(self.y));x,y=self.fixture.get_position();self.fixture.move(x+80,y-35)
        GLib.timeout_add(600,lambda:(print('fixture move:',before,'->',(int(self.x),int(self.y)),flush=True),False)[1])
        GLib.timeout_add_seconds(2,self.demo_throw);return False
    def demo_throw(self):
        self.fixture.destroy();a=self.area();self.raw_move(a.x+int(a.width/2),a.y+80);self.launch_ball(0,-1500)
        GLib.timeout_add_seconds(4,self.demo_side);return False
    def demo_side(self):
        a=self.area();self.raw_move(a.x+a.width-self.canvasw/2,a.y+130);self.launch_ball(1450,-80)
        return False

def main():
    p=argparse.ArgumentParser();p.add_argument('--self-test',action='store_true');p.add_argument('--demo',action='store_true')
    p.add_argument('--size',type=int,default=126,choices=[96,126,160]);p.add_argument('--seconds',type=int,default=0);args=p.parse_args()
    a=extra_atlas()
    if args.self_test:
        assert sum(len(x) for x in a.values())==85
        assert len(BUBBLES)==9 and sum(map(len,BUBBLES.values()))>=60
        assert velocity([(0,0,0),(.1,100,-100)])==(1000,-1000)
        assert speed_step(0,0,100,0,50,1)==(50,0,False)
        assert speed_step(0,0,10,0,50,1)==(10,0,True)
        assert region_for(a['sit'][0],0,0).num_rectangles()>0
        print('PASS: 85 poses, 9 phrase groups /',sum(map(len,BUBBLES.values())),'phrases, fling velocity, movement step, sitting shape')
        return
    lock=open(ROOT/'pet.lock','w')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:print('Bolam Desktop Pet 1.0 allaqachon ishlayapti');return
    pet=Adventure(a,args.size,args.demo)
    if args.seconds:GLib.timeout_add_seconds(args.seconds,lambda:(pet.win.destroy(),False)[1])
    Gtk.main()
if __name__=='__main__':main()
