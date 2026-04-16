"""
esp32_emulateur.py -- Emulateur ESP32 via MQTT
================================================
Simule le comportement de l'ESP32 de la serre directement sur MQTT.
Publie des donnees capteurs realistes et repond aux commandes du dashboard.

Difference avec simulator.py (deprecie) :
  - simulator.py ecrit DIRECTEMENT en base de donnees (court-circuite MQTT)
  - esp32_emulateur.py passe par MQTT comme le vrai ESP32 le ferait

Architecture :
  [Ce script] --MQTT--> [Mosquitto] --MQTT--> [Flask/mqtt_client.py]
  [Flask]     --MQTT--> [Mosquitto] --MQTT--> [Ce script] (commandes)

Usage :
  1. Lancer Mosquitto  : net start mosquitto
  2. Lancer Flask      : python app.py
  3. Lancer ce script  : python esp32_emulateur.py
  4. Ouvrir            : http://localhost:5000

Le dashboard passera en "Connecte" et affichera les donnees en temps reel.
"""

import json
import math
import random
import sys
import time
import threading
from datetime import datetime

try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("[ERREUR] paho-mqtt n'est pas installe.")
    print("         Executez : pip install paho-mqtt")
    sys.exit(1)

# ==================== CONFIGURATION ====================

MQTT_BROKER    = "localhost"
MQTT_PORT      = 1883
MQTT_CLIENT_ID = "esp32-emulateur"

TOPICS_PUB = {
    "dht22":     "serre/capteurs/dht22",
    "sol":       "serre/capteurs/sol",
    "reservoir": "serre/capteurs/reservoir",
    "urgence":   "serre/capteurs/urgence",
    "status":    "serre/status/esp32",
}

TOPICS_SUB = {
    "cmd_pompe_ca":     "serre/commande/pompe_ca",
    "cmd_irrigation":   "serre/commande/irrigation",
    "cmd_electrovanne": "serre/commande/electrovanne",
}

SENSOR_INTERVAL    = 5    # secondes entre chaque lecture capteurs
HEARTBEAT_INTERVAL = 30   # secondes entre chaque heartbeat

# ==================== ETAT ====================

state = {
    "pompe_ca":       False,
    "irrigation":     False,
    "electrovanne":   False,
    "urgence":        False,
    "pompe_ca_start": 0,
    "pompe_ca_duree": 0,
    "uptime_start":   time.time(),
}

stats = {"published": 0, "received": 0, "errors": 0}
client_instance = None
running = True

# ==================== SIMULATION CAPTEURS ====================

def simuler_capteurs():
    """
    Genere des valeurs capteurs realistes pour une serre tomate.
    Cycle jour/nuit + bruit gaussien comme sur le vrai materiel.
    """
    t = time.time()
    hour = datetime.now().hour

    # Temperature : cycle jour/nuit entre 18-34 deg C
    day_factor = math.sin(math.pi * (hour - 6) / 12) if 6 <= hour <= 18 else -0.3
    temperature = 25.0 + 6.0 * day_factor + random.gauss(0, 0.4)
    temperature = round(max(15.0, min(38.0, temperature)), 1)

    # Humidite air : inverse de la temperature, 45-80%
    humidite_air = 62.0 - 9.0 * day_factor + random.gauss(0, 1.5)
    humidite_air = round(max(30.0, min(90.0, humidite_air)), 1)

    # Humidite sol : varie lentement (cycle 10 minutes)
    humidite_sol = 50.0 + 12.0 * math.sin(t / 600) + random.gauss(0, 1.2)
    # La pompe d'irrigation augmente l'humidite
    if state["irrigation"]:
        humidite_sol = min(85.0, humidite_sol + 20.0)
    humidite_sol = round(max(20.0, min(85.0, humidite_sol)), 1)

    # Niveau reservoir : diminue lentement (cycle 2h -> de 90% a 40%)
    cycle_reservoir = (t % 7200) / 7200
    niveau_reservoir = 88.0 - 48.0 * cycle_reservoir + random.gauss(0, 0.8)
    niveau_reservoir = round(max(10.0, min(95.0, niveau_reservoir)), 1)

    return temperature, humidite_air, humidite_sol, niveau_reservoir


# ==================== MQTT CALLBACKS ====================

def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print("[MQTT] Connecte au broker Mosquitto.")
        for key, topic in TOPICS_SUB.items():
            client.subscribe(topic)
            print(f"[MQTT] Abonne a {topic}")
        # Annoncer la connexion ESP32 immediatement
        client.publish(
            TOPICS_PUB["status"],
            json.dumps({"connected": True, "uptime": 0, "firmware": "v1.0-emulateur"})
        )
        print("[MQTT] Statut ESP32 = Connecte envoye au dashboard.")
    else:
        print(f"[MQTT] Echec de connexion (code: {rc})")
        if rc == 5:
            print("       Verifiez que Mosquitto est lance : net start mosquitto")


def on_disconnect(client, userdata, flags, rc, properties=None):
    print(f"[MQTT] Deconnecte (code: {rc})")


def on_message(client, userdata, msg):
    """Traitement des commandes Flask -> actionneurs."""
    global state
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        topic   = msg.topic
        now     = datetime.now().strftime("%H:%M:%S")

        if topic == TOPICS_SUB["cmd_pompe_ca"]:
            etat  = payload.get("etat", False)
            duree = payload.get("duree_sec", 30)
            if etat and not state["urgence"]:
                state["pompe_ca"]       = True
                state["pompe_ca_start"] = time.time()
                state["pompe_ca_duree"] = duree
                print(f"[{now}] [CMD] Pompe Ca -> ON (duree: {duree}s)")
            else:
                state["pompe_ca"]       = False
                state["pompe_ca_duree"] = 0
                print(f"[{now}] [CMD] Pompe Ca -> OFF")
            stats["received"] += 1

        elif topic == TOPICS_SUB["cmd_irrigation"]:
            etat = payload.get("etat", False)
            if not state["urgence"]:
                state["irrigation"] = etat
                print(f"[{now}] [CMD] Irrigation -> {'ON' if etat else 'OFF'}")
            stats["received"] += 1

        elif topic == TOPICS_SUB["cmd_electrovanne"]:
            etat = payload.get("etat", False)
            if not state["urgence"]:
                state["electrovanne"] = etat
                print(f"[{now}] [CMD] Electrovanne -> {'ON' if etat else 'OFF'}")
            stats["received"] += 1

    except Exception as e:
        print(f"[MQTT] Erreur traitement commande: {e}")
        stats["errors"] += 1


# ==================== BOUCLE PRINCIPALE ====================

def boucle_capteurs(client):
    """Publie les capteurs toutes les SENSOR_INTERVAL secondes."""
    global running
    last_heartbeat = time.time()
    last_sensor    = 0

    while running:
        now_ts  = time.time()
        now_str = datetime.now().strftime("%H:%M:%S")

        # --- Auto-arret pompe Ca ---
        if state["pompe_ca"] and state["pompe_ca_duree"] > 0:
            elapsed = now_ts - state["pompe_ca_start"]
            if elapsed >= state["pompe_ca_duree"]:
                state["pompe_ca"]       = False
                state["pompe_ca_duree"] = 0
                print(f"[{now_str}] [AUTO] Pompe Ca arretee (duree ecoulee).")

        # --- Lecture capteurs ---
        if now_ts - last_sensor >= SENSOR_INTERVAL:
            last_sensor = now_ts
            temp, hum_air, hum_sol, reservoir = simuler_capteurs()

            # Publier DHT22
            client.publish(TOPICS_PUB["dht22"],
                json.dumps({"temperature": temp, "humidite": hum_air}))

            # Publier sol
            client.publish(TOPICS_PUB["sol"],
                json.dumps({"humidite_sol": hum_sol}))

            # Publier reservoir
            client.publish(TOPICS_PUB["reservoir"],
                json.dumps({"niveau": reservoir}))

            # Publier urgence
            client.publish(TOPICS_PUB["urgence"],
                json.dumps({"urgence": state["urgence"]}))

            # Publier statut ESP32
            uptime = int(now_ts - state["uptime_start"])
            client.publish(TOPICS_PUB["status"],
                json.dumps({"connected": True, "uptime": uptime}))

            stats["published"] += 1

            # Indicateurs actionneurs
            act = []
            if state["pompe_ca"]:     act.append("[Ca]")
            if state["irrigation"]:   act.append("[Irr]")
            if state["electrovanne"]: act.append("[EV]")
            if state["urgence"]:      act.append("[URGENCE]")
            act_str = " ".join(act) if act else "repos"

            print(f"[{now_str}] T={temp}C  H_air={hum_air}%  "
                  f"H_sol={hum_sol}%  Reservoir={reservoir}%  "
                  f"Actionneurs: {act_str}")

        # --- Heartbeat ---
        if now_ts - last_heartbeat >= HEARTBEAT_INTERVAL:
            last_heartbeat = now_ts
            uptime = int(now_ts - state["uptime_start"])
            client.publish(TOPICS_PUB["status"],
                json.dumps({"connected": True, "uptime": uptime, "type": "heartbeat"}))
            print(f"[{now_str}] [HB] Heartbeat -- Uptime: {uptime}s | "
                  f"Publies: {stats['published']} | Commandes: {stats['received']}")

        time.sleep(0.5)


# ==================== MAIN ====================

def main():
    global running, client_instance

    print("=" * 60)
    print("  ESP32 EMULATEUR MQTT -- Serre Tomate Intelligente")
    print("=" * 60)
    print()
    print("  Cet emulateur remplace le pont Wokwi-CLI lorsque")
    print("  la sortie serie de Wokwi CLI n'est pas disponible.")
    print()
    print("  Architecture :")
    print("  [esp32_emulateur] -> MQTT -> Mosquitto -> Flask -> Dashboard")
    print()
    print("  Topics publies :")
    for k, v in TOPICS_PUB.items():
        print(f"    {v}")
    print()
    print("  Ouvrez http://localhost:5000 pour voir le dashboard.")
    print("  Appuyez sur Ctrl+C pour arreter.")
    print("=" * 60)
    print()

    # Creer et connecter le client MQTT
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=MQTT_CLIENT_ID
    )
    client.on_connect    = on_connect
    client.on_disconnect = on_disconnect
    client.on_message    = on_message

    try:
        client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
    except ConnectionRefusedError:
        print("[ERREUR] Impossible de se connecter a Mosquitto.")
        print("         Assurez-vous que Mosquitto est lance :")
        print("         -> net start mosquitto")
        sys.exit(1)
    except Exception as e:
        print(f"[ERREUR] Connexion MQTT echouee : {e}")
        sys.exit(1)

    client.loop_start()
    client_instance = client

    # Attendre que la connexion MQTT soit etablie
    time.sleep(1.5)

    try:
        boucle_capteurs(client)
    except KeyboardInterrupt:
        print("\n[EMULATEUR] Arret demande par l'utilisateur.")
    finally:
        running = False
        # Publier deconnexion avant d'arreter
        try:
            client.publish(TOPICS_PUB["status"], json.dumps({"connected": False}))
            time.sleep(0.3)
        except Exception:
            pass
        client.loop_stop()
        client.disconnect()
        print("[EMULATEUR] Arret propre effectue.")
        print(f"[STATS] Publies: {stats['published']} | "
              f"Commandes recues: {stats['received']} | "
              f"Erreurs: {stats['errors']}")


if __name__ == "__main__":
    main()
