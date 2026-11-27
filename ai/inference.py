#!/usr/bin/env python3
"""YOLOv8 / ONNX inference for the Smart Tomato Greenhouse.

Runs a BER or leaf-disease model on an image (or directory / webcam), writes a
JSON report, and optionally forwards each detection to the Flask REST API so
the deterministic SEC1-SEC9 safety engine can decide whether to act.

Examples:
    python ai/inference.py --model models/yolov8n_ber.onnx --source snapshot.jpg \
        --api-url http://localhost:5000

    python ai/inference.py --model models/yolov8n_feuilles.onnx --source leaf.jpg \
        --task leaf --save detections.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

# Classes mirror config.py in the Flask backend.
BER_CLASSES = ["BER", "Healthy", "Splitting", "Sun-scaled"]
LEAF_CLASSES = [
    "Bacterial_Spot", "Early_Blight", "Late_Blight", "Leaf_Mold",
    "Septoria_Leaf_Spot", "Spider_Mites", "Target_Spot",
    "Yellow_Leaf_Curl_Virus", "Mosaic_Virus", "Healthy",
]


def _load_model(model_path: Path):
    """Load an ONNX model with onnxruntime, or a .pt model with Ultralytics."""
    if model_path.suffix.lower() == ".onnx":
        try:
            import cv2
            import numpy as np
            import onnxruntime as ort
        except ImportError as exc:
            raise SystemExit("Install ai/requirements.txt (onnxruntime, opencv-python, numpy)") from exc

        session = ort.InferenceSession(str(model_path), providers=["CPUExecutionProvider"])
        input_name = session.get_inputs()[0].name

        def _onnx_predict(frame):
            image = cv2.resize(frame, (640, 640))
            image = image[:, :, ::-1].transpose(2, 0, 1).astype("float32") / 255.0
            # YOLOv8 ONNX exports usually return [1, 4+nc, 8400].
            outputs = session.run(None, {input_name: image[None, ...]})[0]
            return outputs

        return _onnx_predict, "onnx"

    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("Install ai/requirements.txt (ultralytics) for .pt models") from exc

    model = YOLO(str(model_path))

    def _pt_predict(frame):
        results = model(frame, imgsz=640, verbose=False)
        return results[0]

    return _pt_predict, "ultralytics"


def _ultralytics_detections(result, classes: list[str], confidence: float) -> list[dict[str, Any]]:
    detections = []
    for box in result.boxes:
        score = float(box.conf.item())
        if score < confidence:
            continue
        class_id = int(box.cls.item())
        detections.append({
            "classe": classes[class_id] if class_id < len(classes) else str(class_id),
            "confiance": round(score, 4),
        })
    return detections


def _onnx_detections(raw, classes: list[str], confidence: float) -> list[dict[str, Any]]:
    """Decode a YOLOv8 ONNX output tensor into (class, confidence) pairs.

    This is intentionally dependency-light; for full NMS use Ultralytics'
    ONNX wrapper. Shape: [1, 4 + num_classes, num_boxes].
    """
    import numpy as np

    predictions = np.asarray(raw)
    if predictions.ndim != 3:
        return []
    pred = predictions[0]  # [4+nc, boxes]
    num_classes = pred.shape[0] - 4
    if num_classes <= 0:
        return []

    detections = []
    for i in range(pred.shape[1]):
        scores = pred[4: 4 + num_classes, i]
        class_id = int(scores.argmax())
        score = float(scores[class_id])
        if score < confidence:
            continue
        detections.append({
            "classe": classes[class_id] if class_id < len(classes) else str(class_id),
            "confiance": round(score, 4),
        })
    return detections[:50]


def _iter_images(source: Path):
    if source.is_dir():
        for path in sorted(source.glob("*")):
            if path.suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp"}:
                yield path
    else:
        yield source


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="models/yolov8n_ber.onnx", help="Path to .onnx or .pt weights")
    parser.add_argument("--source", default="snapshot.jpg", help="Image, directory of images, or 'webcam'")
    parser.add_argument("--task", choices=["ber", "leaf"], default="ber", help="Which classifier/classes to use")
    parser.add_argument("--conf", type=float, default=0.75, help="Minimum confidence (default 0.75 = SEC8)")
    parser.add_argument("--api-url", default="", help="Flask base URL, e.g. http://localhost:5000")
    parser.add_argument("--save", default="", help="Write the full report to this JSON file")
    args = parser.parse_args()

    model_path = Path(args.model)
    if not model_path.exists():
        print(f"Model not found: {model_path}. Train one with ai/train_yolo.py.", file=sys.stderr)
        return 2

    classes = BER_CLASSES if args.task == "ber" else LEAF_CLASSES
    endpoint = "/api/detection/ber" if args.task == "ber" else "/api/detection/leaf"
    predict, backend = _load_model(model_path)

    import cv2  # noqa: E402  (imported after dependency check)

    if args.source == "webcam":
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("Cannot open webcam", file=sys.stderr)
            return 2
        frames = []
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            frames.append(("webcam", frame))
            if len(frames) >= 1:
                break
        cap.release()
    else:
        source = Path(args.source)
        if not source.exists():
            print(f"Source not found: {source}", file=sys.stderr)
            return 2
        frames = [(str(p), cv2.imread(str(p))) for p in _iter_images(source)]

    report = []
    for name, frame in frames:
        if frame is None:
            continue
        raw = predict(frame)
        if backend == "onnx":
            detections = _onnx_detections(raw, classes, args.conf)
        else:
            detections = _ultralytics_detections(raw, classes, args.conf)

        entry = {
            "source": name,
            "task": args.task,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "detections": detections or [{"classe": "Healthy", "confiance": 1.0}],
        }
        report.append(entry)
        print(json.dumps(entry, ensure_ascii=False))

        if args.api_url:
            for detection in entry["detections"]:
                payload = {
                    "classe": detection["classe"],
                    "confiance": detection["confiance"],
                }
                try:
                    response = requests.post(f"{args.api_url.rstrip('/')}{endpoint}", json=payload, timeout=10)
                    print(f"  -> {response.status_code} {response.text[:200]}")
                except requests.RequestException as exc:
                    print(f"  -> API call failed: {exc}", file=sys.stderr)

    if args.save:
        Path(args.save).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"Report saved to {args.save}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
