"""Optional offline visible facial expression adapter for JARVIS.
Input is an explicitly supplied RGB frame, never opens a camera or sends data.
Blendshape scores describe geometry, NOT confidence about emotion or intent.
"""
from pathlib import Path
from typing import Any
import time
from mediapipe import Image, ImageFormat
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
import numpy as np

class VisibleExpression:
    def __init__(self, model_path: str, num_faces: int = 1):
        if not Path(model_path).is_file():
            raise FileNotFoundError("Face Landmarker model is missing")
        options = vision.FaceLandmarkerOptions(
            base_options=python.BaseOptions(model_asset_path=model_path),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=num_faces,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=False,
            min_face_detection_confidence=0.55,
            min_face_presence_confidence=0.55,
        )
        self.detector=vision.FaceLandmarker.create_from_options(options)

    def analyze(self, rgb: np.ndarray, *, authorized: bool=False) -> dict[str,Any]:
        # Explicit caller permission. No camera or image retention.
        if not authorized:
            return {"status":"not_authorized", "faces":[]}
        if rgb.ndim != 3 or rgb.shape[2] != 3 or rgb.dtype != np.uint8:
            raise ValueError("Expected uint8 RGB frame with three channels")
        start=time.perf_counter()
        result=self.detector.detect(Image(image_format=ImageFormat.SRGB, data=np.ascontiguousarray(rgb)))
        observations=[]
        for face in result.face_blendshapes:
            s={x.category_name:float(x.score) for x in face}
            def avg(*names):
                return sum(s.get(n,0.0) for n in names)/len(names)
            geometry={
                "mouth_corner_lift":avg("mouthSmileLeft","mouthSmileRight"),
                "mouth_corner_down":avg("mouthFrownLeft","mouthFrownRight"),
                "brow_lift":avg("browInnerUp","browOuterUpLeft","browOuterUpRight"),
                "brow_lower":avg("browDownLeft","browDownRight"),
                "jaw_open":s.get("jawOpen",0.0),
                "eye_closure":avg("eyeBlinkLeft","eyeBlinkRight"),
                "eye_wide":avg("eyeWideLeft","eyeWideRight"),
            }
            # Tunable geometry thresholds, not calibrated emotions.
            descriptions=[k for k,val in geometry.items() if val>=0.6]
            observations.append({"visible_geometry":{k:round(v,3) for k,v in geometry.items()},
                "visible_cues":descriptions or ["no_strong_visible_cue"],
                "blendshape_count":len(s)})
        return {"status":"ok" if observations else "no_face","faces":observations,
                "elapsed_ms":round((time.perf_counter()-start)*1000,2),
                "limitation":"Visible facial movements only; not internal emotion, intent, identity, or diagnosis."}

    def close(self):
        self.detector.close()
