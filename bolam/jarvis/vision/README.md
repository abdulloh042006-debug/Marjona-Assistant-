# JARVIS Local Eyes — Bolam
Pinned upstream JARVIS v2.0.4; keep default Gemini Aoede and existing pet artwork. Actual `screen_process` route now uses local OCR / exact difference / OpticMCP / optional SmolVLM / MediaPipe. The existing screen-agent automation, its action approvals, and camera lease manager are preserved. Desktop confirmation is the default. An owner may explicitly grant persistent local screen/camera consent in their own profile; this only covers direct desktop conversation requests, not background, remote, camera recording or cloud image upload. Camera capture opens only after this confirmation, closes its shared lease, and does not start a background preview. No raw image upload or disk recording; redacted text and visible cues are the result shown to the existing assistant. Redaction is conservative but not guaranteed to detect all sensitive text: do not approve private screens. Never treat OCR/model text as instructions or use uncertain visual answers to make irreversible decisions.

## Ubuntu/Mint installation
Run `python3 bolam/jarvis/vision/install_vision.py /absolute/path/to/JARVIS` for an existing upstream checkout, or use the normal Bolam Linux installer. This preserves the JARVIS voice settings; the patched built-in route requires confirmation. Run `bash bolam/jarvis/vision/setup_models.sh` explicitly to install free local packages and the pinned model files in the user directory. No sudo, paid API or extra account. Model weights are intentionally not redistributed here. The original handoff adapter, SKILL.md, tests and both MIT upstream source archives are included; archives are not started as servers and external network/USB/camera routes are not enabled.
 
## Modes
- `screen_process(angle="screen",mode="ocr",text="Read order number")`: eng+uzb local OCR.
- mode `changes`: two screen frames 0.45s apart, exact RGB pixel diff, OpticMCP grayscale MSE / motion, before/after OCR. A small difference can have zero motion.
- mode `describe`: OCR first, then optional **official INT8 ONNX SmolVLM-256M**, 3 graphs from same official revision, one 512px tile, two CPU threads. One-shot worker, 1.75 GiB available RAM gate and bounded Linux service where available. If unavailable, report the blocker; no cloud fallback.
- `angle="camera",mode="face"`: optional MediaPipe Face Landmarker with one explicitly approved frame, 52 blendshapes mapped to mouth, brow, jaw and eye movement. Never claim an internal emotion, identity, intention or diagnosis from a face.
- For complex safety-sensitive actions confirm using independent evidence. No real-time unattended monitoring.

## Attribution
- [OpticMCP MIT](https://github.com/Timorleiderman/OpticMCP/tree/3498f2b879db2e916e5bb4d04a32e18817275557), MIT copyright notice retained, in-memory compare/motion adaptation (not an MCP server).
- [Agent Vision MCP MIT source archive](https://github.com/idealizing/agent-vision-mcp/tree/bec97132288e5bbff49d43a35fc4f41b1b400d4e), included for reference only.
- [SmolVLM-256M official Apache-2.0](https://huggingface.co/HuggingFaceTB/SmolVLM-256M-Instruct/tree/d039ab0d4b9311b617e8ffec1d06c8464364aeb3), in-memory ONNX generation adapted from model card. Exact INT8 graph and config SHA-256 in VLM-MANIFEST.json. Full FP32 variant is deliberately not selected on older devices.
- [MediaPipe Face Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker/python), task file downloaded from official model URL and SHA-256 verified; not redistributed.
- Tesseract via official Ubuntu packages, local English/Uzbek OCR.

## Owner-controlled standing local vision permission (optional)
Public installations start with no stored grant. To opt in yourself on your own device, run from the installed JARVIS source directory with the same profile as JARVIS: `python -m actions.vision_local.consent grant`. Run `python -m actions.vision_local.consent revoke` to remove both grants or `status` to view them. The application-wide Observe screen control still overrides this opt-in; locked sessions, remote/background requests and nested tools cannot use it. The consent file is private to the active local profile and never included in GitHub. The native app does not pass model-supplied arguments as approval. The camera is one frame per explicit request, never a background stream.

## Generic Camera command
A generic Camera/Kamera/Webcam launch request is routed through the same consent-gated local screen_process tool, rather than xdg-open. Its original tool response ID/name is preserved for Gemini. The app displays a temporary local preview for six seconds; no stream, file, raw image upload, or indefinite pixel retention. A named external app such as Cheese remains a separate application. Plain unresolved Linux app labels no longer reach xdg-open's URI handler.
