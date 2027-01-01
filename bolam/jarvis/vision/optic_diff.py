"""In-memory OpticMCP adaptation (MIT, Copyright 2025 Timor).
Based on compare_mse and detect_motion at 3498f2b879db2e916e5bb4d04a32e18817275557.
No file, stream, camera or network input. Pixel-exact comparison is separate.
"""
import cv2
import numpy as np
def motion(rgb1,rgb2,*,authorized=False,threshold=25):
    if not authorized:raise PermissionError("Explicit capture permission required")
    a,b=np.asarray(rgb1),np.asarray(rgb2)
    if a.shape!=b.shape:return {"resize_changed":True}
    if a.ndim!=3 or a.shape[2]!=3 or a.dtype!=np.uint8 or b.dtype!=np.uint8:raise ValueError("RGB uint8 required")
    if not 0<=threshold<=255:raise ValueError("Threshold")
    gray1=cv2.cvtColor(a,cv2.COLOR_RGB2GRAY)
    gray2=cv2.cvtColor(b,cv2.COLOR_RGB2GRAY)
    delta=gray1.astype(np.float64)-gray2.astype(np.float64)
    mse=float((delta**2).mean())
    g1=cv2.GaussianBlur(gray1,(21,21),0);g2=cv2.GaussianBlur(gray2,(21,21),0)
    _,mask=cv2.threshold(cv2.absdiff(g1,g2),int(threshold),255,cv2.THRESH_BINARY)
    mask=cv2.dilate(mask,None,iterations=2)
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    changed=int(np.count_nonzero(mask));percent=100*changed/mask.size
    regions=[list(map(int,cv2.boundingRect(c))) for c in contours if cv2.contourArea(c)>500][:24]
    return {"mse":round(mse,4),"motion_percentage":round(percent,4),"motion_detected":percent>1.0,"regions_xywh":regions,"note":"Motion threshold misses small text changes; compare exact pixels and OCR."}
