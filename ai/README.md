# AI pipeline

Two YOLOv8n detectors feed the decision engine:

| Task | Classes | Model file (not committed) | Action on detection |
|---|---|---|---|
| `ber` | `BER`, `Healthy`, `Splitting`, `Sun-scaled` | `models/yolov8n_ber.onnx` | BER ≥ 0.75 → safety-checked calcium injection |
| `leaf` | 10 PlantVillage classes (+ `Healthy`) | `models/yolov8n_feuilles.onnx` | Alert + agronomic recommendation, never an automatic injection |

## 1. Train

Export a Roboflow / PlantVillage dataset in YOLOv8 format, then:

```bash
pip install -r ai/requirements.txt
python ai/train_yolo.py --data dataset/ber/data.yaml --task ber --export onnx
python ai/train_yolo.py --data dataset/leaf/data.yaml --task leaf --epochs 120
```

`data.yaml` must declare the class names in the same order as `config.py` (`BER_CLASSES` / `LEAF_CLASSES`). Training produces `runs/detect/*/weights/best.pt`, validation plots, and `models/*.onnx` for the Pi.

**Weights are not committed** — export them locally or download them from your training run. `models/` is listed in `.gitignore`.

## 2. Infer

```bash
python ai/inference.py --model models/yolov8n_ber.onnx --source snapshot.jpg --conf 0.75
python ai/inference.py --model models/yolov8n_ber.onnx --source images/ \
    --api-url http://localhost:5000 --save detections.json
```

`inference.py` accepts `.onnx` (ONNX Runtime, the Pi deployment format) or `.pt` (Ultralytics). It prints JSON, optionally writes a report, and optionally POSTs each detection to `/api/detection/ber` or `/api/detection/leaf`.

## 3. Safety boundary

The inference script **never** talks to the pumps. It only writes detections. The Flask backend calls `decision.check_safety_rules()` (SEC1–SEC9) before any fertigation command is published to MQTT. See the root README for the full rule table.
