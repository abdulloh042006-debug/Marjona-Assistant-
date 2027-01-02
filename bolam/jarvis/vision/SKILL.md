---
name: jarvis-local-eyes
description: Inspect an explicitly authorized camera frame or screenshot with local OCR, exact image-change detection, optional SmolVLM and visible facial movement analysis. Use for JARVIS camera/screen questions, not passive monitoring.
---
# JARVIS local eyes

1. Use JARVIS's existing permission-gated screen or shared camera capture. Never start a camera or capture in the background. A standing owner permission does not authorize surveillance, remote or task-agent capture.
2. Prefer OCR for text and numbers; run exact frame change detection before deciding whether small text changed. Use OCR text comparison when pixel changes are small. Do not treat motion detection as proof nothing changed.
3. Use the local 256M VLM only for semantic questions not answered by the lightweight route. It is slow on CPU, and can count objects incorrectly. Do not send private images to an external API by default.
4. If user asks about visible facial expressions, call the optional MediaPipe adapter on the authorized RGB frame. Return observable geometry (mouth-corner lift, brows, jaw, eyes), not a definite emotion, identity, medical condition or intent. Return no_face when absent.
5. Never execute actions automatically solely from a vision guess. Uncertain values need verification. Discard raw frames unless user specifically requests saving.

Use screen_process with angle screen/camera and mode auto, ocr, changes, describe or face. A desktop approval is required unless the owner has enabled standing consent for this exact local source; standing consent applies only to explicit current desktop conversation requests; the capture is analyzed locally and only a redacted observation is handed back to the existing assistant. The screen agent's existing permission and action controls remain intact. Keep existing JARVIS voice settings untouched.

Generic Camera / Kamera / Webcam requests belong to screen_process(angle=camera), never open_app. A one-shot local camera preview appears for 6 seconds and releases its pixels on hide. To describe the scene choose describe; for visible facial movements choose face.
