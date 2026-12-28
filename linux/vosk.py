"""Tiny stdlib binding for the documented Vosk C API. No downloads at runtime."""
import ctypes as ct
import os
from pathlib import Path
from functools import lru_cache

@lru_cache(maxsize=1)
def _lib():
    lib=ct.CDLL(str(Path(__file__).resolve().parent/"runtime/libvosk.so"))
    P,S,I,F=ct.c_void_p,ct.c_char_p,ct.c_int,ct.c_float
    for name,result,args in [
        ("set_log_level",None,[I]),("model_new",P,[S]),("model_free",None,[P]),
        ("model_find_word",I,[P,S]),("recognizer_new",P,[P,F]),
        ("recognizer_new_grm",P,[P,F,S]),("recognizer_free",None,[P]),
        ("recognizer_accept_waveform",I,[P,S,I]),("recognizer_set_words",None,[P,I]),
        ("recognizer_final_result",S,[P]),("recognizer_partial_result",S,[P]),
        ("recognizer_result",S,[P]),("recognizer_reset",None,[P])]:
        fn=getattr(lib,"vosk_"+name);fn.argtypes=args;fn.restype=result
    return lib

def SetLogLevel(level):
    _lib().vosk_set_log_level(level)

class Model:
    handle=None
    def __init__(self,path):
        self.lib=_lib()
        self.handle=self.lib.vosk_model_new(os.fsencode(path))
        if not self.handle:raise RuntimeError("O‘zbekcha modelni yuklab bo‘lmadi.")
    def vosk_model_find_word(self,text):
        return self.lib.vosk_model_find_word(self.handle,text.encode("utf-8"))
    def __del__(self):
        if self.handle:
            self.lib.vosk_model_free(self.handle);self.handle=None

class KaldiRecognizer:
    handle=None
    def __init__(self,model,rate,grammar=None):
        self.model=model;self.lib=_lib()
        if grammar is None:self.handle=self.lib.vosk_recognizer_new(model.handle,float(rate))
        else:self.handle=self.lib.vosk_recognizer_new_grm(model.handle,float(rate),grammar.encode("utf-8"))
        if not self.handle:raise RuntimeError("Nutq tahlili ishga tushmadi.")
    def SetWords(self,enabled):self.lib.vosk_recognizer_set_words(self.handle,int(enabled))
    def AcceptWaveform(self,data):
        data=bytes(data)
        if len(data)%2:raise ValueError("16-bit PCM required")
        rc=self.lib.vosk_recognizer_accept_waveform(self.handle,data,len(data))
        if rc<0:raise RuntimeError("Nutq tahlilida xato.")
        return bool(rc)
    def Result(self):return self.lib.vosk_recognizer_result(self.handle).decode()
    def FinalResult(self):return self.lib.vosk_recognizer_final_result(self.handle).decode()
    def PartialResult(self):return self.lib.vosk_recognizer_partial_result(self.handle).decode()
    def Reset(self):self.lib.vosk_recognizer_reset(self.handle)
    def __del__(self):
        if self.handle:
            self.lib.vosk_recognizer_free(self.handle);self.handle=None
