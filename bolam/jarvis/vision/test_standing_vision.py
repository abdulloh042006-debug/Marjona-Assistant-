from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image,ImageDraw,ImageFont
from tests.test_tool_policy import settings,gate,jarvis
from actions.vision_local import consent
from core import tool_gateway,tool_policy
def test_secure_consent_file(tmp_path):
    p=tmp_path/'consent.json'
    assert not consent.enabled('camera',p)
    assert consent.set_consent({'camera','screen'},p)=={'screen','camera'}
    assert consent.enabled('camera',p) and p.stat().st_mode&0o777==0o600
    p.chmod(0o644);assert not consent.enabled('camera',p)
    assert consent.set_consent((),p)==set()
    assert not consent.enabled('screen',p)
    q=tmp_path/'link';q.symlink_to(p);assert not consent.enabled('screen',q)
def test_desktop_consent_no_repeat(jarvis,gate,monkeypatch,tmp_path):
    from plugins import _screen_eyes
    path=tmp_path/'consent.json';monkeypatch.setattr(consent,'consent_path',lambda:path)
    consent.set_consent({'camera','screen'})
    calls=[]
    im=Image.new('RGB',(700,250),'white')
    ImageDraw.Draw(im).text((50,40),'Order 54721',font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',42),fill='black')
    def fake():calls.append(1);return SimpleNamespace(image=im)
    monkeypatch.setattr(_screen_eyes,'capture',fake)
    for _ in range(2):
        r=jarvis.call('screen_process',angle='screen',mode='ocr',text='read order')
        assert '54721' in r['result'],r
        assert 'frame_captured' in r['result']
    assert len(calls)==2 and gate.shown==[]
    consent.set_consent(())
    r=jarvis.call('screen_process',angle='screen',mode='ocr',text='read order')
    assert 'CONFIRMATION_PENDING' in r['result'];assert len(calls)==2
    gate.press(False)
def test_standing_denies_background_and_remote(settings,monkeypatch,tmp_path):
    path=tmp_path/'consent.json';monkeypatch.setattr(consent,'consent_path',lambda:path)
    consent.set_consent({'camera','screen'})
    calls=[]
    g=tool_gateway.ToolGateway(lambda n:tool_gateway.Tool(n,lambda a:calls.append(a)),tool_policy.decide)
    for channel,session in [('task','desktop'),('cloud','desktop'),('telegram','phone')]:
        r=g.authorise('screen_process',{'angle':'camera','mode':'face'},tool_gateway.Caller(channel,session))
        assert isinstance(r,tool_gateway.Answer) and r.status==tool_gateway.DENIED
    assert not calls
def test_observe_disabled_overrides_consent(settings,monkeypatch,tmp_path):
    path=tmp_path/'consent.json';monkeypatch.setattr(consent,'consent_path',lambda:path)
    consent.set_consent({'camera','screen'})
    settings.grants['observe_screen']=False
    assert tool_policy.evaluate('screen_process',{'angle':'camera','mode':'face'}).outcome==tool_policy.DENY
