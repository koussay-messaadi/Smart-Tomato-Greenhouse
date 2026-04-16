"""
serial_bridge.py — Pont entre la simulation Wokwi (wokwi-cli) et le serveur Flask
=====================================================================================
Ce script fait trois choses en parallele :
  1. Lance wokwi-cli en tant que processus enfant avec --serial-log-file
  2. Lit le JSON que l'ESP32 envoie dans le fichier de log serie
  3. Publie les donnees sur les bons topics MQTT que Flask attend

Architecture :
  [Wokwi CLI] --serial-log-file--> [fichier temp] --> [ce script] --MQTT--> [Mosquitto] --> [Flask]
  [Flask] --MQTT--> [Mosquitto] --> [ce script] --stdin--> [Wokwi CLI]

Topics MQTT :
  serre/capteurs/dht22      {"temperature": x, "humidite": x}
  serre/capteurs/sol        {"humidite_sol": x}
  serre/capteurs/reservoir  {"niveau": x}
  serre/capteurs/urgence    {"urgence": true/false}
  serre/status/esp32        {"connected": true}

Usage :
  python serial_bridge.py
"""

import json
import subprocess
import threading
import time
import sys
import os
import tempfile

try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("[ERREUR] paho-mqtt n'est pas installe.")
    print("         Executez : pip install paho-mqtt")
    sys.exit(1)

# ==================== CONFIGURATION ====================

WOKWI_PROJECT_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "esp32", "wokwi"
)

# Token Wokwi CI — fourni par l'environnement, jamais commite dans le depot.
WOKWI_CLI_TOKEN = os.getenv("WOKWI_CLI_TOKEN", "")

MQTT_BROKER    = "localhost"
MQTT_PORT      = 1883
MQTT_CLIENT_ID = "wokwi-bridge"

TOPICS = {
    "dht22":             "serre/capteurs/dht22",
    "sol":               "serre/capteurs/sol",
    "reservoir":         "serre/capteurs/reservoir",
    "urgence":           "serre/capteurs/urgence",
    "status":            "serre/status/esp32",
    "cmd_pompe_ca":      "serre/commande/pompe_ca",
    "cmd_irrigation":    "serre/commande/irrigation",
    "cmd_electrovanne":  "serre/commande/electrovanne",
}

# ==================== VARIABLES GLOBALES ====================

wokwi_process       = None
mqtt_client_instance = None
bridge_running      = True
stats               = {"published": 0, "received": 0, "errors": 0}

# Chemin du fichier temporaire de log serie (cree au demarrage)
SERIAL_LOG_FILE = os.path.join(tempfile.gettempdir(), "wokwi_serial.log")

# ==================== MQTT ====================

def on_mqtt_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        print("[MQTT] Connecte au broker Mosquitto.")
        client.subscribe(TOPICS["cmd_pompe_ca"])
        client.subscribe(TOPICS["cmd_irrigation"])
        client.subscribe(TOPICS["cmd_electrovanne"])
        print("[MQTT] En ecoute des commandes Flask -> Wokwi.")
    else:
        print(f"[MQTT] Echec de connexion, code: {rc}")


def on_mqtt_disconnect(client, userdata, flags, rc, properties=None):
    print(f"[MQTT] Deconnecte (code: {rc}).")


def on_mqtt_message(client, userdata, msg):
    """Quand Flask publie une commande, on la transmet en JSON au stdin de Wokwi."""
    global wokwi_process
    try:
        payload = json.loads(msg.payload.decode("utf-8"))
        topic   = msg.topic

        if topic == TOPICS["cmd_pompe_ca"]:
            etat  = "ON" if payload.get("etat") else "OFF"
            duree = payload.get("duree_sec", 30)
            cmd   = json.dumps({"action": "pompe_ca", "etat": etat, "duree_sec": duree})
        elif topic == TOPICS["cmd_irrigation"]:
            etat = "ON" if payload.get("etat") else "OFF"
            cmd  = json.dumps({"action": "irrigation", "etat": etat})
        elif topic == TOPICS["cmd_electrovanne"]:
            etat = "ON" if payload.get("etat") else "OFF"
            cmd  = json.dumps({"action": "electrovanne", "etat": etat})
        else:
            return

        if wokwi_process and wokwi_process.stdin:
            try:
                wokwi_process.stdin.write(cmd + "\n")
                wokwi_process.stdin.flush()
                print(f"[BRIDGE] Commande envoyee a Wokwi : {cmd}")
                stats["received"] += 1
            except Exception:
                pass

    except Exception as e:
        print(f"[BRIDGE] Erreur traitement commande MQTT: {e}")
        stats["errors"] += 1


def start_mqtt():
    global mqtt_client_instance
    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=MQTT_CLIENT_ID
    )
    client.on_connect    = on_mqtt_connect
    client.on_disconnect = on_mqtt_disconnect
    client.on_message    = on_mqtt_message

    try:
        client.connect(MQTT_BROKER, MQTT_PORT)
        client.loop_start()
        mqtt_client_instance = client
        print(f"[MQTT] Client demarre -> broker {MQTT_BROKER}:{MQTT_PORT}")
        return client
    except ConnectionRefusedError:
        print("[ERREUR] Impossible de se connecter a Mosquitto.")
        print("         Verifiez que Mosquitto est lance (net start mosquitto).")
        sys.exit(1)


def publish_sensor_data(data: dict):
    """Convertit le JSON capteurs de l'ESP32 en messages MQTT pour Flask."""
    global mqtt_client_instance
    if not mqtt_client_instance:
        return

    temp      = data.get("temperature")
    hum_air   = data.get("humidite_air")
    hum_sol   = data.get("humidite_sol")
    reservoir = data.get("niveau_reservoir")
    urgence   = data.get("urgence", False)

    if temp is not None and hum_air is not None:
        mqtt_client_instance.publish(TOPICS["dht22"],
            json.dumps({"temperature": temp, "humidite": hum_air}))

    if hum_sol is not None:
        mqtt_client_instance.publish(TOPICS["sol"],
            json.dumps({"humidite_sol": hum_sol}))

    if reservoir is not None and reservoir >= 0:
        mqtt_client_instance.publish(TOPICS["reservoir"],
            json.dumps({"niveau": reservoir}))

    mqtt_client_instance.publish(TOPICS["urgence"],
        json.dumps({"urgence": urgence}))

    mqtt_client_instance.publish(TOPICS["status"],
        json.dumps({"connected": True}))

    stats["published"] += 1
    print(f"[BRIDGE] Publie -> T={temp}°C  H_air={hum_air}%  "
          f"H_sol={hum_sol}%  Reservoir={reservoir}%  Urgence={urgence}")


# ==================== WOKWI CLI ====================

def find_wokwi_exe():
    """Cherche l'executable wokwi-cli dans le dossier du projet."""
    for name in ["wokwi-cli.exe", "wokwi-cli-win-x64.exe",
                 "wokwi-cli-win-x64", "wokwi-cli-windows-x64.exe"]:
        path = os.path.join(WOKWI_PROJECT_DIR, name)
        if os.path.isfile(path):
            return path
    return None


def launch_wokwi():
    """Lance wokwi-cli avec --serial-log-file pour capturer la sortie serie de l'ESP32."""
    global wokwi_process

    if not os.path.isdir(WOKWI_PROJECT_DIR):
        print(f"[ERREUR] Dossier introuvable : {WOKWI_PROJECT_DIR}")
        sys.exit(1)

    exe = find_wokwi_exe()
    if not exe:
        print("[ERREUR] wokwi-cli est introuvable dans le dossier esp32/wokwi.")
        print("         Telechargez-le depuis https://github.com/wokwi/wokwi-cli/releases")
        sys.exit(1)

    print(f"[WOKWI] Executable trouve : {exe}")

    # Creer / vider le fichier de log serie
    with open(SERIAL_LOG_FILE, "w", encoding="utf-8") as f:
        f.write("")

    cmd = [
        exe,
        "--timeout", "0",
        "--serial-log-file", SERIAL_LOG_FILE,
        "."
    ]

    env = os.environ.copy()
    if WOKWI_CLI_TOKEN:
        env["WOKWI_CLI_TOKEN"] = WOKWI_CLI_TOKEN

    print(f"[WOKWI] Lancement dans : {WOKWI_PROJECT_DIR}")
    print(f"[WOKWI] Log serie      : {SERIAL_LOG_FILE}")

    wokwi_process = subprocess.Popen(
        cmd,
        cwd=WOKWI_PROJECT_DIR,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,   # On n'a plus besoin du stdout du CLI
        stderr=subprocess.DEVNULL,   # ni du stderr
        text=True,
        env=env,
    )
    print(f"[WOKWI] Processus lance (PID: {wokwi_process.pid})")
    return wokwi_process


def read_serial_log():
    """
    Lit le fichier de log serie en temps reel (comme 'tail -f').
    Chaque ligne JSON est analysee et publiee sur MQTT.
    """
    global bridge_running

    print(f"[WOKWI] Lecture du log serie : {SERIAL_LOG_FILE}")
    print("[WOKWI] En attente de la sortie Serial de l'ESP32...")

    # Attendre que le fichier existe
    for _ in range(30):
        if os.path.exists(SERIAL_LOG_FILE):
            break
        time.sleep(0.5)

    try:
        with open(SERIAL_LOG_FILE, "r", encoding="utf-8", errors="replace") as f:
            while bridge_running:
                raw_line = f.readline()
                if not raw_line:
                    # Pas de nouvelle ligne, verifier si Wokwi est encore en vie
                    if wokwi_process and wokwi_process.poll() is not None:
                        break
                    time.sleep(0.1)
                    continue

                line = raw_line.strip()
                if not line:
                    continue

                print(f"[ESP32] {line}")

                if not line.startswith("{"):
                    continue

                try:
                    data     = json.loads(line)
                    msg_type = data.get("type")

                    if msg_type == "capteurs":
                        publish_sensor_data(data)

                    elif msg_type == "urgence":
                        if mqtt_client_instance:
                            payload = json.dumps({"urgence": data.get("urgence", True)})
                            mqtt_client_instance.publish(TOPICS["urgence"], payload)
                            print(f"[BRIDGE] URGENCE publiee : {payload}")

                    elif msg_type == "heartbeat":
                        uptime = data.get("uptime", 0)
                        print(f"[WOKWI] Heartbeat - Uptime: {uptime}s")
                        if mqtt_client_instance:
                            mqtt_client_instance.publish(TOPICS["status"],
                                json.dumps({"connected": True, "uptime": uptime}))

                except json.JSONDecodeError:
                    pass
                except Exception as e:
                    print(f"[BRIDGE] Erreur traitement ligne: {e}")
                    stats["errors"] += 1

    except Exception as e:
        print(f"[WOKWI] Erreur lecture log serie: {e}")


def print_stats():
    """Affiche les statistiques toutes les 60 secondes."""
    while bridge_running:
        time.sleep(60)
        if bridge_running:
            print(f"\n[STATS] Messages publies: {stats['published']} | "
                  f"Commandes recues: {stats['received']} | "
                  f"Erreurs: {stats['errors']}\n")


# ==================== MAIN ====================

def main():
    global bridge_running

    print("=" * 60)
    print("  WOKWI <-> FLASK BRIDGE")
    print("  Serre Tomate Intelligente -- Pont de simulation")
    print("=" * 60)
    print()

    # Etape 1 : Connecter MQTT
    start_mqtt()
    time.sleep(1)

    # Etape 2 : Thread statistiques
    t_stats = threading.Thread(target=print_stats, daemon=True)
    t_stats.start()

    print()
    print("[BRIDGE] Systeme demarre. Ctrl+C pour arreter.")
    print("[BRIDGE] Ouvrez http://localhost:5000 pour voir le dashboard.")
    print()

    try:
        while bridge_running:
            # Lancer Wokwi
            launch_wokwi()
            time.sleep(2)  # Laisser Wokwi demarrer

            # Lire le log serie dans un thread
            t_log = threading.Thread(target=read_serial_log, daemon=True)
            t_log.start()

            # Attendre que Wokwi s'arrete (5 min timeout gratuit)
            while bridge_running and wokwi_process and wokwi_process.poll() is None:
                time.sleep(1)

            if not bridge_running:
                break

            print("\n[WOKWI] Simulation terminee (limite API atteinte).")
            print("[WOKWI] Redemarrage dans 3 secondes...")
            t_log.join(timeout=2)
            time.sleep(3)

    except KeyboardInterrupt:
        print("\n[BRIDGE] Arret demande par l'utilisateur.")
    finally:
        bridge_running = False
        if wokwi_process:
            try:
                wokwi_process.terminate()
            except Exception:
                pass
        if mqtt_client_instance:
            mqtt_client_instance.loop_stop()
            mqtt_client_instance.disconnect()
        print("[BRIDGE] Arret propre effectue.")


if __name__ == "__main__":
    main()
