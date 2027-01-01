"""Bolam local phrase modes. No network, microphone, or personal identity."""
import os, random, json, time, uuid
from pathlib import Path
SOFT=['Voy, ehtiyot bo‘ling!', 'E-e, shunaqami?', 'Mayli, yana urinib ko‘ramiz!', 'Meni sal avaylang-da!']
PLAYFUL=['Meni raketa deb o‘yladingizmi?', 'Hali ham uchyapman-ku!', 'Voy, sho‘xlik ham kerak!', 'Endi choy olib berasiz!']
STRONG=['Jin ursin, yana uchdim!', 'Voy dod, bu nima bo‘ldi!', 'E, bo‘ldi-da, sal ehtiyot!', 'Buncha sho‘xlik, ey!', 'Chort, yana yiqildim!', 'Dabba qo‘nish bo‘ldi!', 'Latta kabi uchib ketdim!']
RETURN=['Mana, qaytdim!', 'Qaytdim! Endi chiroyli o‘ynaymiz.', 'Hehe, yana shu yerdaman!', 'Xo‘p, bu safar ehtiyot bo‘lamiz.']
AFFECTION=['Siz bilan birga ishlash maroqli!', 'Menga salom berasizmi?', 'Birga biror qiziq ish qilamizmi?', 'Ishlaringizga omad, do‘stim!', 'Meni Bolam deb chaqiring!', 'Tanaffusga vaqt bormi?']
class Mood:
    def __init__(self, root=None, rng=None):
        self.mode='friendly' # every new launch requires explicit opt-in for strong language
        self.root=Path(root or os.environ.get('XDG_CONFIG_HOME',Path.home()/'.config'))/'bolam'
        self.rng=rng or random
    @property
    def vocabulary(self): return self.root/'roast-phrases.txt'
    def prepare_vocabulary(self):
        self.root.mkdir(parents=True,exist_ok=True)
        if not self.vocabulary.exists():
            self.vocabulary.write_text('# Bir satrga bitta hazil. Faqat ixtiyoriy dag‘al hazil rejimi.\n# Shaxsiy haqorat, tahdid va kamsitish yozmang.\n'+'\n'.join(STRONG)+'\n',encoding='utf-8')
        return self.vocabulary
    def custom(self):
        if self.mode!='roast': return []
        try:
            if self.vocabulary.stat().st_size>8192:return []
            lines=self.vocabulary.read_text(encoding='utf-8').splitlines()
            return [s for x in lines if (s:=x.strip()) and not s.startswith('#') and 3<=len(s)<=90 and s.isprintable()][:64]
        except (OSError,UnicodeError): return []
    def pick(self,kind,fallback):
        if kind=='return': return self.rng.choice(RETURN)
        if kind=='grumpy':
            return self.rng.choice({'friendly':SOFT,'playful':PLAYFUL,'roast':STRONG+self.custom()}[self.mode])
        if kind in ('click','hello','idle') and self.rng.random()<.55: return self.rng.choice(AFFECTION)
        return self.rng.choice(fallback)


def read_bridge(path,last='',now=None):
    try:
        path=Path(path)
        if not path.is_file() or path.stat().st_size>4096:return None
        event=json.loads(path.read_text(encoding='utf-8'))
        age=(time.time() if now is None else now)-float(event['created_at'])
        if event['version']!=1 or not -2<=age<=30 or event['id']==last:return None
        uuid.UUID(event['id'])
        if event['mood'] not in ('friendly','playful','grumpy'):return None
        text=event['text']
        if not isinstance(text,str) or not 1<=len(text)<=90 or not text.isprintable():return None
        return event
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return None
