"""SmolVLM-256M-Instruct official INT8 ONNX graphs, pinned revision.
Generation loop adapted from Apache-2.0 HuggingFaceTB model card.
No file/URL input beyond pinned local model; one RGB array; no remote code.
"""
import time
from pathlib import Path
import numpy as np
from PIL import Image
from eyes_router import _image
class OnnxLocalVLM:
    def __init__(self,root):self.root=Path(root)
    def ask(self,rgb,question,*,authorized=False,max_new_tokens=24):
        im=_image(rgb,authorized)
        if not 1<=max_new_tokens<=32:raise ValueError("Bounded answer")
        import onnxruntime as ort
        from transformers import AutoConfig,AutoProcessor
        t=time.perf_counter()
        config=AutoConfig.from_pretrained(self.root,local_files_only=True,trust_remote_code=False)
        processor=AutoProcessor.from_pretrained(self.root,local_files_only=True,trust_remote_code=False)
        # OCR handles small print. A single tile avoids 2048px multi-crop compute on old CPU.
        processor.image_processor.do_image_splitting=False
        processor.image_processor.size={"longest_edge":512}
        im.thumbnail((512,512),Image.Resampling.LANCZOS)
        opt=ort.SessionOptions();opt.intra_op_num_threads=2;opt.inter_op_num_threads=1
        opt.execution_mode=ort.ExecutionMode.ORT_SEQUENTIAL
        opt.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        def session(name):return ort.InferenceSession(str(self.root/"onnx"/(name+"_int8.onnx")),sess_options=opt,providers=["CPUExecutionProvider"])
        vision=session("vision_encoder");embed=session("embed_tokens");decode=session("decoder_model_merged")
        prompt=processor.apply_chat_template([{"role":"user","content":[{"type":"image"},{"type":"text","text":question[:400]}]}],add_generation_prompt=True,tokenize=False)
        inputs=processor(text=prompt,images=[im],return_tensors="np")
        ids=inputs["input_ids"].astype(np.int64);mask=inputs["attention_mask"].astype(np.int64)
        pos=np.cumsum(mask,axis=-1).astype(np.int64)
        tc=config.text_config
        past={f"past_key_values.{layer}.{kv}":np.zeros((1,tc.num_key_value_heads,0,tc.head_dim),np.float32) for layer in range(tc.num_hidden_layers) for kv in ("key","value")}
        out=[];image_features=None
        for i in range(max_new_tokens):
            em=embed.run(None,{"input_ids":ids})[0]
            if image_features is None:
                image_features=vision.run(["image_features"],{"pixel_values":inputs["pixel_values"].astype(np.float32),"pixel_attention_mask":inputs["pixel_attention_mask"].astype(np.bool_)})[0]
                em[inputs["input_ids"]==config.image_token_id]=image_features.reshape(-1,image_features.shape[-1])
            logits,*present=decode.run(None,dict(inputs_embeds=em,attention_mask=mask,position_ids=pos,**past))
            ids=logits[:,-1].argmax(-1,keepdims=True).astype(np.int64)
            out.append(int(ids[0,0]));mask=np.ones_like(ids);pos=pos[:,-1:]+1
            for key,value in zip(past,present):past[key]=value
            if ids[0,0]==tc.eos_token_id:break
        return {"answer":processor.batch_decode(np.asarray([out],np.int64),skip_special_tokens=True)[0].strip(),"seconds":round(time.perf_counter()-t,2),"backend":"SmolVLM-256M official INT8 ONNX; one 512px tile","warning":"Model may misread or miscount; verify important observations."}
