# Smart Tomato Greenhouse

**An IoT + computer-vision prototype that detects tomato disease and runs calcium fertigation only when nine safety rules agree.**

[![Python](https://img.shields.io/badge/Python-3.11-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-000000?style=flat-square&logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![YOLOv8](https://img.shields.io/badge/YOLOv8-042A65?style=flat-square&logo=ultralytics&logoColor=white)](https://docs.ultralytics.com/)
[![ESP32](https://img.shields.io/badge/ESP32-E7352C?style=flat-square&logo=espressif&logoColor=white)](https://www.espressif.com/)
[![MQTT](https://img.shields.io/badge/MQTT-660066?style=flat-square&logo=mqtt&logoColor=white)](https://mqtt.org/)
[![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat-square&logo=sqlite&logoColor=white)](https://sqlite.org/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white)](https://docker.com/)

![Landing page](docs/screenshots/landing_hero.png)

## Overview

This is the PFE prototype: a connected greenhouse that watches tomato plants and acts on what it sees.

- **Raspberry Pi 4** — Flask dashboard + REST API, SQLite history, ONNX inference, decision engine.
- **ESP32** — DHT22 air temperature/humidity, soil moisture, HC-SR04 tank level, dosing pump, irrigation pump and solenoid valve.
- **MQTT (Mosquitto)** — telemetry from ESP32 to Pi, commands from Pi to ESP32.
- **YOLOv8** — Blossom-End Rot on fruit (BER, `BER` / `Healthy` / `Splitting` / `Sun-scaled`) plus 10 PlantVillage leaf diseases.

AI detections do not activate pumps directly. Every injection passes through the deterministic safety gate in `decision.py`, so a false positive cannot overdose the plants.

## Architecture

```mermaid
flowchart LR
    subgraph Sensors["ESP32 + Wokwi simulation"]
        DHT[DHT22] --> ESP
        SOIL[Soil moisture] --> ESP
        TANK[HC-SR04 tank level] --> ESP
        ESP -->|MQTT telemetry| BROKER
        BROKER -->|MQTT commands| ACT[Dosing pump / irrigation / valve]
    end

    subgraph Pi["Raspberry Pi 4"]
        BROKER[Mosquitto]
        BROKER --> FLASK[Flask + MQTT listener]
        CAM[Camera] --> AI[YOLOv8 ONNX inference]
        AI -->|detections| FLASK
        FLASK --> RULES{SEC1-SEC9<br/>safety engine}
        RULES -->|allowed| ACT
        FLASK <--> DB[(SQLite)]
    end

    FLASK --> UI[Web dashboard + REST API]
```

## Dashboard

| Live monitoring | Detections |
|---|---|
| ![Dashboard overview](docs/screenshots/dashboard_overview.png) | ![Detections](docs/screenshots/dashboard_detections.png) |
| **Alerts & history** | **Manual commands** |
| ![Alerts](docs/screenshots/dashboard_alertes.png) | ![Commands](docs/screenshots/dashboard_commandes.png) |

## Calcium fertigation safety rules

`SEC1–SEC9` are enforced in [`decision.py`](decision.py). Every automatic or manual injection is checked first.

| Rule | Guard | Threshold / action |
|---|---|---|
| SEC1 | Maximum injection duration | 60 s per injection (hard clamp on manual requests) |
| SEC2 | Maximum injections per 24 h | 3 |
| SEC3 | Cooldown between injections | 4 h |
| SEC4 | Reservoir level | ≥ 20 % (per latest sensor reading) |
| SEC5 | Sensor availability | No recent sensor data → block injection |
| SEC6 | Emergency stop | Active → block all injections |
| SEC7 | System state | Paused (`system_active = 0`) → block |
| SEC8 | Confidence gate | BER detection must reach ≥ 0.75 confidence |
| SEC9 | Manual validation | If enabled, requires dashboard confirmation |

Blocked attempts are recorded as a `bloque` fertigation plus an alert — the system explains *why* it refused.

## MQTT topics

Defined in [`config.py`](config.py):

| Direction | Topic |
|---|---|
| ESP32 → Pi | `serre/capteurs/dht22` |
| ESP32 → Pi | `serre/capteurs/sol` |
| ESP32 → Pi | `serre/capteurs/reservoir` |
| ESP32 → Pi | `serre/capteurs/urgence` |
| ESP32 → Pi | `serre/status/esp32` |
| Pi → ESP32 | `serre/commande/pompe_ca` |
| Pi → ESP32 | `serre/commande/irrigation` |
| Pi → ESP32 | `serre/commande/electrovanne` |

## REST API

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/`, `/dashboard` | Landing page + dashboard |
| `GET` | `/api/sensors/live`, `/api/sensors/latest`, `/api/sensors/history` | Telemetry |
| `GET` | `/api/detections` | Detection history |
| `POST` | `/api/detection/ber`, `/api/detection/leaf` | Record an AI detection (and evaluate fertigation) |
| `GET` | `/api/fertigations` | Injection history |
| `POST` | `/api/fertigation/manual` | Manually request an injection (safety-checked) |
| `GET` | `/api/safety/check` | Evaluate all safety rules |
| `GET` | `/api/alerts` · `POST` | Read / acknowledge alerts |
| `GET`/`POST` | `/api/config` | Runtime thresholds and modes |
| `POST` | `/api/emergency`, `/api/irrigation` | Emergency stop / irrigation override |
| `GET` | `/api/stats`, `/api/status` | Aggregated stats and system health |

## Hardware

| Component | Role | ESP32 pin (see `esp32/serre_esp32/`) |
|---|---|---|
| DHT22 | Air temperature + humidity | digital input |
| Capacitive soil sensor | Soil moisture | analog input |
| HC-SR04 | Reservoir level | trigger / echo |
| Dosing pump | Calcium injection | relay output |
| Irrigation pump | Watering | relay output |
| Solenoid valve | Irrigation routing | relay output |

The same firmware runs in [Wokwi](https://wokwi.com/) (`esp32/wokwi/`) for hardware-free testing.

## AI pipeline

```
ai/
├── inference.py      YOLOv8 / ONNX inference → JSON → optional POST to the Flask API
├── train_yolo.py     Ultralytics training template + ONNX export
├── requirements.txt
└── README.md
```

The trained weights (`models/yolov8n_ber.onnx`, `models/yolov8n_feuilles.onnx`) are **not committed** — they are produced by `train_yolo.py` and placed in `models/` locally. Inference posts results to `/api/detection/ber` and `/api/detection/leaf`, where the safety engine decides what (if anything) happens next.

```bash
python ai/inference.py --model models/yolov8n_ber.onnx --source snapshot.jpg \
  --api-url http://localhost:5000 --conf 0.75
```

## Quick start

### No hardware needed

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python simulator.py       # publishes simulated MQTT telemetry
python app.py             # dashboard at http://localhost:5000
```

### Docker (Flask + Mosquitto)

```bash
cp .env.example .env
docker compose up --build
# dashboard: http://localhost:5000
```

### Real ESP32

Open `esp32/serre_esp32/` in Arduino IDE / PlatformIO, set the broker IP in `config.h`, flash, then watch `serre/capteurs/#` in your MQTT client.

## Project structure

```
Smart-Tomato-Greenhouse/
├── app.py, config.py, database.py, decision.py, mqtt_client.py
├── simulator.py, esp32_emulateur.py, serial_bridge.py
├── templates/            landing + dashboard (French UI)
├── static/               CSS, JS, images
├── ai/                   YOLOv8 training + inference
├── esp32/                Arduino firmware + Wokwi simulation
├── docs/screenshots/     real UI screenshots
└── docker-compose.yml
```

## Roadmap

- [ ] Replace SQLite with TimescaleDB for long-term telemetry
- [ ] Per-plant treatment zones instead of a single greenhouse-wide decision
- [ ] Calibration UI for the HC-SR04 tank level
- [ ] OTA firmware updates for the ESP32

## Contact

[Mohamed Koussay Ben Messadi](https://github.com/koussay-messaadi) · mohamedkoussay.benmessadi@esprit.tn
