#!/usr/bin/env python3
"""Generate Windows allowlist, using the same offline Uzbek lexicon as Linux.
Unknown tokens remain decoys for recognition and never become actions."""
import json,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/"linux"))
from voicecore import PHRASES,grammar_for,intent
from uzbek import norm
from base import PREFIXES
import shutil,importlib.util
binding=root/"build/vosk.py"
shutil.copyfile(root/"linux/vosk.py",binding)
spec=importlib.util.spec_from_file_location("build_vosk",binding)
vosk=importlib.util.module_from_spec(spec);spec.loader.exec_module(vosk)
Model,SetLogLevel=vosk.Model,vosk.SetLogLevel
SetLogLevel(-1);model=Model(str(root/"build/runtime/model"))
grammar=grammar_for(model)
actions={"calculator","files","editor","wake","sleep","stop","time","date","check","help","cancel","finish","dictate","search","editor+dictate","files+calculator","calculator+files","louder","quieter","mute","unmute","firefox","site","comma","period","question","undo_word","restart_text"}
lookup={}
for raw in (*grammar,*(p+" "+q for p in PREFIXES for phrases in PHRASES.values() for q in phrases)):
    key=intent(raw)
    if key in actions:lookup[norm(raw)]=key
for prefix in PREFIXES:
    for ask,action in (("qaydlar","dictate"),("daftarni och","editor"),("ovoz sozlamalarini och","sound"),("sozlamalarni och","settings")):
        lookup[norm(prefix+" "+ask)]=action
        if all(model.vosk_model_find_word(w)>=0 for w in (prefix+" "+ask).split()):grammar.append(prefix+" "+ask)
assert lookup["yordamchi kal kul ya tor och"]=="calculator"
assert not lookup.get("yordamchi hisoblagichni ochma")
out={"grammar":sorted(set(grammar)-{"[unk]"})+["[unk]"],"actions":lookup}
(root/"windows/commands.json").write_text(json.dumps(out,sort_keys=True,ensure_ascii=False,indent=2)+"\n")
print(len(out["grammar"]),"utterances including decoys,",len(lookup),"mapped forms,",len(set(lookup.values())),"intents")
