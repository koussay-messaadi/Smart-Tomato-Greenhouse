"""
Configuration globale du système Serre Tomate Intelligente.
Centralise tous les paramètres ajustables du projet.
"""

import os

# --- Chemins ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("SERRE_DB_PATH", os.path.join(BASE_DIR, "serre.db"))
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
MODEL_DIR = os.path.join(BASE_DIR, "models")

# --- Flask ---
# Surchargeables par variables d'environnement (voir .env.example / Docker).
FLASK_HOST = os.getenv("FLASK_HOST", "0.0.0.0")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "true").lower() in ("1", "true", "yes", "on")
SECRET_KEY = os.getenv("SECRET_KEY", "serre-tomate-intelligente-2026")

# --- MQTT (Mosquitto) ---
MQTT_BROKER_HOST = os.getenv("MQTT_BROKER_HOST", "localhost")
MQTT_BROKER_PORT = int(os.getenv("MQTT_BROKER_PORT", "1883"))
MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "serre-rpi-backend")

# Topics MQTT
MQTT_TOPICS = {
    "dht22":        "serre/capteurs/dht22",
    "sol":          "serre/capteurs/sol",
    "reservoir":    "serre/capteurs/reservoir",
    "urgence":      "serre/capteurs/urgence",
    "status_esp":   "serre/status/esp32",
    "cmd_pompe_ca": "serre/commande/pompe_ca",
    "cmd_irrigation": "serre/commande/irrigation",
    "cmd_electrovanne": "serre/commande/electrovanne",
}

# --- Intelligence Artificielle ---
BER_MODEL_PATH = os.path.join(MODEL_DIR, "yolov8n_ber.onnx")
LEAF_MODEL_PATH = os.path.join(MODEL_DIR, "yolov8n_feuilles.onnx")
CAPTURE_INTERVAL_SEC = 600  # 10 minutes
IMAGE_SIZE = 640
BER_CONFIDENCE_THRESHOLD = 0.75

# Classes
BER_CLASSES = ["BER", "Healthy", "Splitting", "Sun-scaled"]
LEAF_CLASSES = [
    "Bacterial_Spot", "Early_Blight", "Late_Blight",
    "Leaf_Mold", "Septoria_Leaf_Spot", "Spider_Mites",
    "Target_Spot", "Yellow_Leaf_Curl_Virus", "Mosaic_Virus", "Healthy"
]

# --- Regles de securite fertigation Ca ---
CA_MAX_DURATION_SEC = 60        # SEC1: duree max par injection
CA_MAX_PER_DAY = 3              # SEC2: max injections par 24h
CA_COOLDOWN_HOURS = 4           # SEC3: temps min entre 2 injections
CA_MIN_RESERVOIR_PCT = 20.0     # SEC4: niveau reservoir minimum (%)

# --- Seuils capteurs ---
TEMP_MIN = 10.0   # Temperature min acceptable (°C)
TEMP_MAX = 40.0   # Temperature max acceptable (°C)
HUM_AIR_MIN = 30.0
HUM_AIR_MAX = 90.0
HUM_SOL_MIN = 20.0
HUM_SOL_MAX = 80.0

# --- Recommandations maladies feuilles ---
LEAF_RECOMMENDATIONS = {
    "Bacterial_Spot": "Appliquer un fongicide a base de cuivre. Retirer les feuilles infectees. Eviter l'arrosage par aspersion.",
    "Early_Blight": "Appliquer un fongicide (mancozebe ou chlorothalonil). Ameliorer la circulation d'air. Pailler le sol.",
    "Late_Blight": "Traitement urgent au fongicide systemique. Retirer immediatement les parties infectees. Risque de propagation rapide.",
    "Leaf_Mold": "Reduire l'humidite de la serre. Ameliorer la ventilation. Appliquer un fongicide si necessaire.",
    "Septoria_Leaf_Spot": "Retirer les feuilles basses infectees. Appliquer un fongicide. Eviter les eclaboussures d'eau.",
    "Spider_Mites": "Appliquer un acaricide ou un savon insecticide. Augmenter l'humidite ambiante. Introduire des predateurs naturels.",
    "Target_Spot": "Appliquer un fongicide preventif. Ameliorer l'espacement entre les plants. Retirer les debris vegetaux.",
    "Yellow_Leaf_Curl_Virus": "Aucun traitement curatif. Controler les aleurodes (vecteurs). Utiliser des varietes resistantes.",
    "Mosaic_Virus": "Aucun traitement curatif. Retirer les plants infectes. Desinfecter les outils. Controler les pucerons.",
    "Healthy": "Aucune action requise. Plant en bonne sante.",
}
