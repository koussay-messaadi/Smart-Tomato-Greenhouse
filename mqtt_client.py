"""
Client MQTT pour la communication avec l'ESP32.
Recoit les donnees capteurs et envoie les commandes aux actionneurs.
En mode simulation (sans Mosquitto), les messages sont ignores silencieusement.
"""

import json
import threading
import time
import os
from datetime import datetime

from config import MQTT_BROKER_HOST, MQTT_BROKER_PORT, MQTT_CLIENT_ID, MQTT_TOPICS
from database import insert_sensor_data, insert_alert

# Stockage en memoire des dernieres valeurs recues (pour le dashboard temps reel)
live_data = {
    "temperature": None,
    "humidite_air": None,
    "humidite_sol": None,
    "niveau_reservoir": None,
    "esp32_connected": False,
    "last_update": None,
}

_mqtt_client = None
_mqtt_connected = False


def _on_connect(client, userdata, flags, rc, properties=None):
    """Callback de connexion au broker MQTT."""
    global _mqtt_connected
    if rc == 0:
        _mqtt_connected = True
        print("[MQTT] Connecte au broker Mosquitto.")
        # S'abonner a tous les topics capteurs
        client.subscribe(MQTT_TOPICS["dht22"])
        client.subscribe(MQTT_TOPICS["sol"])
        client.subscribe(MQTT_TOPICS["reservoir"])
        client.subscribe(MQTT_TOPICS["urgence"])
        client.subscribe(MQTT_TOPICS["status_esp"])
        print("[MQTT] Abonne a tous les topics capteurs.")
    else:
        _mqtt_connected = False
        print(f"[MQTT] Echec de connexion, code: {rc}")


def _on_disconnect(client, userdata, flags, rc, properties=None):
    """Callback de deconnexion."""
    global _mqtt_connected
    _mqtt_connected = False
    print(f"[MQTT] Deconnecte du broker (code: {rc}).")


def _on_message(client, userdata, msg):
    """Callback de reception de message MQTT."""
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        topic = msg.topic
        now = datetime.now().isoformat()
        live_data["last_update"] = now

        if topic == MQTT_TOPICS["dht22"]:
            live_data["temperature"] = payload.get("temperature")
            live_data["humidite_air"] = payload.get("humidite")

        elif topic == MQTT_TOPICS["sol"]:
            live_data["humidite_sol"] = payload.get("humidite_sol")

        elif topic == MQTT_TOPICS["reservoir"]:
            live_data["niveau_reservoir"] = payload.get("niveau")

        elif topic == MQTT_TOPICS["urgence"]:
            if payload.get("urgence"):
                from decision import toggle_emergency_stop
                toggle_emergency_stop(activate=True)

        elif topic == MQTT_TOPICS["status_esp"]:
            live_data["esp32_connected"] = True

        # Enregistrer en BDD periodiquement (si toutes les valeurs sont disponibles)
        if all(v is not None for k, v in live_data.items() if k not in ("esp32_connected", "last_update")):
            insert_sensor_data(
                live_data["temperature"],
                live_data["humidite_air"],
                live_data["humidite_sol"],
                live_data["niveau_reservoir"]
            )

    except json.JSONDecodeError:
        print(f"[MQTT] Message invalide sur {msg.topic}: {msg.payload}")
    except Exception as e:
        print(f"[MQTT] Erreur traitement message: {e}")


def publish_command(topic_key, payload_dict):
    """Publier une commande MQTT vers l'ESP32."""
    global _mqtt_client
    if _mqtt_client and _mqtt_connected:
        topic = MQTT_TOPICS.get(topic_key, topic_key)
        payload_dict["timestamp"] = datetime.now().isoformat()
        _mqtt_client.publish(topic, json.dumps(payload_dict))
        print(f"[MQTT] Commande envoyee sur {topic}: {payload_dict}")
        return True
    else:
        print(f"[MQTT] Impossible d'envoyer la commande: broker non connecte.")
        return False


def start_mqtt():
    """Demarrer le client MQTT dans un thread separee."""
    global _mqtt_client
    try:
        import paho.mqtt.client as mqtt
        _mqtt_client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"{MQTT_CLIENT_ID}-{os.getpid()}"
        )
        _mqtt_client.on_connect = _on_connect
        _mqtt_client.on_disconnect = _on_disconnect
        _mqtt_client.on_message = _on_message

        _mqtt_client.connect_async(MQTT_BROKER_HOST, MQTT_BROKER_PORT)
        _mqtt_client.loop_start()
        print(f"[MQTT] Client demarre (broker: {MQTT_BROKER_HOST}:{MQTT_BROKER_PORT}).")
    except ImportError:
        print("[MQTT] paho-mqtt non installe. Mode sans MQTT.")
    except Exception as e:
        print(f"[MQTT] Impossible de se connecter au broker: {e}")
        print("[MQTT] Le systeme fonctionne sans MQTT (mode dashboard seulement).")


def stop_mqtt():
    """Arreter le client MQTT."""
    global _mqtt_client
    if _mqtt_client:
        _mqtt_client.loop_stop()
        _mqtt_client.disconnect()
        print("[MQTT] Client arrete.")


def get_live_data():
    """Retourner les dernieres valeurs capteurs en memoire."""
    return dict(live_data)


def is_connected():
    """Verifier si le client MQTT est connecte au broker."""
    return _mqtt_connected
