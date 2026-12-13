# Pretrained YOLOv8n weights

VisionGuard uses the lightweight pretrained **YOLOv8n detection** model, `yolov8n.pt`. No model is trained.

The setup command below downloads official Ultralytics weights into this folder. Run it from the VisionGuard project root, after installing `requirements.txt`:

```sh
.venv/bin/python -c "from yolo_detector import ROOT; from ultralytics import YOLO; YOLO(str(ROOT / 'models' / 'yolov8n.pt'), task='detect')"
```

On Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe`.

The weights are ignored by Git. After setup, detection uses this local file without downloading anything during normal playback. A missing/corrupt model gives a readable Live View error; other Flask pages keep working.
