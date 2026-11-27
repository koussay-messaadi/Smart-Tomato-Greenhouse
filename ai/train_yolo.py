#!/usr/bin/env python3
"""Training template for the two greenhouse detectors (Ultralytics YOLOv8n).

Dataset layout expected (Roboflow / PlantVillage export, YOLOv8 format):

    dataset/
    ├── data.yaml           # names: [BER, Healthy, Splitting, Sun-scaled]
    ├── images/train|val
    └── labels/train|val

Usage:
    python ai/train_yolo.py --data dataset/ber/data.yaml --task ber --export onnx
    python ai/train_yolo.py --data dataset/leaf/data.yaml --task leaf --epochs 120
"""
from __future__ import annotations

import argparse
from pathlib import Path

from ultralytics import YOLO


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", required=True, help="Path to data.yaml")
    parser.add_argument("--task", choices=["ber", "leaf"], default="ber")
    parser.add_argument("--model", default="yolov8n.pt", help="Base weights (yolov8n.pt recommended for Pi 4)")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch", type=int, default=16)
    parser.add_argument("--device", default="cpu", help="'cpu' or '0' for GPU")
    parser.add_argument("--export", choices=["none", "onnx"], default="onnx")
    parser.add_argument("--output", default="models", help="Where to write the exported model")
    args = parser.parse_args()

    if not Path(args.data).exists():
        raise SystemExit(f"Dataset config not found: {args.data}")

    model = YOLO(args.model)
    model.train(
        data=args.data,
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        device=args.device,
        project="runs/detect",
        name=f"{args.task}_yolov8n",
        # Augmentation well suited to greenhouse photography.
        hsv_h=0.015,
        hsv_s=0.5,
        hsv_v=0.4,
        flipud=0.2,
        fliplr=0.5,
        mosaic=1.0,
        patience=15,
    )

    # Print the validation summary so results.csv / confusion_matrix.png can be
    # committed under docs/training/ without committing the weights themselves.
    metrics = model.val(data=args.data, imgsz=args.imgsz, device=args.device)
    print(f"mAP@0.5: {metrics.box.map50:.4f}")

    if args.export == "onnx":
        output = Path(args.output)
        output.mkdir(parents=True, exist_ok=True)
        filename = "yolov8n_ber.onnx" if args.task == "ber" else "yolov8n_feuilles.onnx"
        path = model.export(format="onnx", imgsz=args.imgsz, dynamic=True, simplify=True)
        Path(path).replace(output / filename)
        print(f"Exported {output / filename}")


if __name__ == "__main__":
    main()
