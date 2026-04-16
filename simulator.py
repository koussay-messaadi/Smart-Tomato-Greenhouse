"""
Simulateur pour tester le systeme sans materiel physique.
Genere des donnees capteurs realistes et des detections IA fictives.

Usage:
    python simulator.py

Ce script envoie des donnees directement a la BDD (pas besoin de MQTT/Mosquitto).
Il simule ce que feraient l'ESP32 (capteurs) et le module IA (detections).
"""

import time
import random
import math
from datetime import datetime
from database import init_db, insert_sensor_data, get_latest_sensors
from decision import process_ber_detection, process_leaf_detection
from config import BER_CLASSES, LEAF_CLASSES


def simulate_sensors():
    """
    Generer des valeurs capteurs realistes pour une serre tomate.
    Les valeurs oscillent autour de moyennes typiques avec du bruit.
    """
    t = time.time()
    # Temperature : oscille entre 20-32°C avec cycle jour/nuit
    hour = datetime.now().hour
    day_factor = math.sin(math.pi * (hour - 6) / 12) if 6 <= hour <= 18 else -0.3
    temperature = 25.0 + 5.0 * day_factor + random.gauss(0, 0.5)
    temperature = round(max(15, min(38, temperature)), 1)

    # Humidite air : 50-75%, inverse de la temperature
    humidite_air = 65.0 - 8.0 * day_factor + random.gauss(0, 2)
    humidite_air = round(max(30, min(90, humidite_air)), 1)

    # Humidite sol : varie lentement, 40-65%
    humidite_sol = 52.0 + 8.0 * math.sin(t / 600) + random.gauss(0, 1.5)
    humidite_sol = round(max(20, min(80, humidite_sol)), 1)

    # Niveau reservoir : diminue lentement (reset a 90% periodiquement)
    cycle = (t % 7200) / 7200  # cycle de 2h
    niveau_reservoir = 90.0 - 50.0 * cycle + random.gauss(0, 1)
    niveau_reservoir = round(max(10, min(95, niveau_reservoir)), 1)

    return temperature, humidite_air, humidite_sol, niveau_reservoir


def simulate_detection():
    """
    Simuler une detection IA (BER ou maladie feuille).
    Probabilites realistes : la plupart des detections sont saines.
    """
    # 60% chance de detection fruit, 40% feuille
    if random.random() < 0.6:
        # Detection fruit
        # 70% healthy, 20% BER, 5% splitting, 5% sun-scaled
        r = random.random()
        if r < 0.70:
            classe = "Healthy"
        elif r < 0.90:
            classe = "BER"
        elif r < 0.95:
            classe = "Splitting"
        else:
            classe = "Sun-scaled"

        # Confiance : 60-98% selon la classe
        if classe == "BER":
            confiance = round(random.uniform(0.55, 0.95), 3)
        else:
            confiance = round(random.uniform(0.70, 0.98), 3)

        return "ber", classe, confiance
    else:
        # Detection feuille
        # 60% healthy, 40% maladie aleatoire
        if random.random() < 0.60:
            classe = "Healthy"
        else:
            maladies = [c for c in LEAF_CLASSES if c != "Healthy"]
            classe = random.choice(maladies)

        confiance = round(random.uniform(0.65, 0.97), 3)
        return "feuille", classe, confiance


def run_simulator():
    """Boucle principale du simulateur."""
    print("=" * 60)
    print("  Serre Tomate Intelligente — Simulateur")
    print("=" * 60)
    print()
    print("Ce simulateur genere des donnees fictives pour tester le")
    print("dashboard sans avoir besoin du materiel physique.")
    print()
    print("  - Donnees capteurs : toutes les 5 secondes")
    print("  - Detections IA   : toutes les 30 secondes")
    print()
    print("Le serveur Flask (app.py) doit etre lance en parallele.")
    print("Ouvrez http://localhost:5000 pour voir les donnees.")
    print()
    print("Appuyez sur Ctrl+C pour arreter.")
    print("=" * 60)
    print()

    # Initialiser la BDD
    init_db()

    sensor_interval = 5     # secondes entre chaque mesure capteur
    detect_interval = 30    # secondes entre chaque detection IA
    last_detect = 0
    cycle = 0

    try:
        while True:
            cycle += 1
            now = datetime.now().strftime("%H:%M:%S")

            # --- Capteurs ---
            temp, hum_air, hum_sol, reservoir = simulate_sensors()
            insert_sensor_data(temp, hum_air, hum_sol, reservoir)
            print(f"[{now}] Capteurs: T={temp}C  H_air={hum_air}%  H_sol={hum_sol}%  Reservoir={reservoir}%")

            # --- Detection IA (toutes les 30s) ---
            if time.time() - last_detect >= detect_interval:
                det_type, classe, confiance = simulate_detection()
                last_detect = time.time()

                if det_type == "ber":
                    result = process_ber_detection(classe, confiance)
                else:
                    result = process_leaf_detection(classe, confiance)

                print(f"[{now}] Detection: {det_type.upper()} -> {classe} ({confiance*100:.1f}%)")
                if result.get("action"):
                    print(f"         Action: {result['action']} — {result['message']}")
                else:
                    print(f"         {result.get('message', '')}")
                print()

            time.sleep(sensor_interval)

    except KeyboardInterrupt:
        print("\nSimulateur arrete.")


if __name__ == "__main__":
    run_simulator()
