"""
Application Flask — Backend + API REST du systeme Serre Tomate Intelligente.
Point d'entree principal du serveur.
"""

import os
from flask import Flask, render_template, jsonify, request
from database import (
    init_db, get_latest_sensors, get_detections, get_fertigations,
    get_alerts, get_config, get_stats, mark_alert_read,
    mark_all_alerts_read, update_config, get_sensor_history
)
from decision import (
    process_ber_detection, process_leaf_detection,
    trigger_manual_fertigation, toggle_emergency_stop, check_safety_rules
)
from mqtt_client import start_mqtt, stop_mqtt, get_live_data, is_connected, publish_command
from config import FLASK_HOST, FLASK_PORT, FLASK_DEBUG, SECRET_KEY, UPLOAD_DIR

app = Flask(__name__)
app.secret_key = SECRET_KEY

# Creer le dossier uploads s'il n'existe pas
os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(os.path.join(app.static_folder, "uploads"), exist_ok=True)


# ============================================================
# PAGES HTML
# ============================================================

@app.route("/")
def landing():
    """Page d'accueil / landing page."""
    return render_template("landing.html")


@app.route("/dashboard")
def dashboard():
    """Dashboard de monitoring."""
    return render_template("dashboard.html")


# ============================================================
# API — Donnees capteurs
# ============================================================

@app.route("/api/sensors/live")
def api_sensors_live():
    """Donnees capteurs en temps reel (depuis memoire MQTT, avec fallback BDD)."""
    data = get_live_data()
    data["mqtt_connected"] = is_connected()
    # Fallback : si pas de donnees MQTT, lire la derniere entree en BDD
    if data.get("temperature") is None:
        db_sensors = get_latest_sensors(limit=1)
        if db_sensors:
            s = db_sensors[0]
            data["temperature"] = s.get("temperature")
            data["humidite_air"] = s.get("humidite_air")
            data["humidite_sol"] = s.get("humidite_sol")
            data["niveau_reservoir"] = s.get("niveau_reservoir")
            data["last_update"] = s.get("timestamp")
    return jsonify(data)


@app.route("/api/sensors/latest")
def api_sensors_latest():
    """Dernieres mesures capteurs depuis la BDD."""
    sensors = get_latest_sensors(limit=1)
    return jsonify(sensors[0] if sensors else {})


@app.route("/api/sensors/history")
def api_sensors_history():
    """Historique capteurs sur N heures."""
    hours = request.args.get("hours", 24, type=int)
    history = get_sensor_history(hours)
    return jsonify(history)


# ============================================================
# API — Detections IA
# ============================================================

@app.route("/api/detections")
def api_detections():
    """Liste des dernieres detections."""
    limit = request.args.get("limit", 20, type=int)
    dtype = request.args.get("type", None)
    detections = get_detections(limit, dtype)
    return jsonify(detections)


@app.route("/api/detection/ber", methods=["POST"])
def api_detect_ber():
    """Soumettre une detection BER (utilise par le module IA ou le simulateur)."""
    data = request.json
    classe = data.get("classe", "BER")
    confiance = data.get("confiance", 0.0)
    image_path = data.get("image_path", None)
    result = process_ber_detection(classe, confiance, image_path)
    return jsonify(result)


@app.route("/api/detection/leaf", methods=["POST"])
def api_detect_leaf():
    """Soumettre une detection de maladie foliaire."""
    data = request.json
    classe = data.get("classe", "Healthy")
    confiance = data.get("confiance", 0.0)
    image_path = data.get("image_path", None)
    result = process_leaf_detection(classe, confiance, image_path)
    return jsonify(result)


# ============================================================
# API — Fertigation
# ============================================================

@app.route("/api/fertigations")
def api_fertigations():
    """Liste des evenements de fertigation."""
    limit = request.args.get("limit", 20, type=int)
    fertigations = get_fertigations(limit)
    return jsonify(fertigations)


@app.route("/api/fertigation/manual", methods=["POST"])
def api_manual_fertigation():
    """Declencher une injection Ca manuelle."""
    data = request.json or {}
    duration = data.get("duree_sec", None)
    result = trigger_manual_fertigation(duration)
    if result["success"]:
        publish_command("cmd_pompe_ca", {"action": "pompe_ca", "etat": "ON", "duree_sec": duration or 60, "declencheur": "manuel"})
    return jsonify(result)


@app.route("/api/safety/check")
def api_safety_check():
    """Verifier les conditions de securite actuelles."""
    result = check_safety_rules()
    return jsonify({"passed": result.passed, "reason": result.reason})


# ============================================================
# API — Alertes
# ============================================================

@app.route("/api/alerts")
def api_alerts():
    """Liste des alertes."""
    limit = request.args.get("limit", 30, type=int)
    unread = request.args.get("unread", "false").lower() == "true"
    alerts = get_alerts(limit, unread)
    return jsonify(alerts)


@app.route("/api/alerts/read/<int:alert_id>", methods=["POST"])
def api_mark_alert_read(alert_id):
    """Marquer une alerte comme lue."""
    mark_alert_read(alert_id)
    return jsonify({"success": True})


@app.route("/api/alerts/read-all", methods=["POST"])
def api_mark_all_alerts_read():
    """Marquer toutes les alertes comme lues."""
    mark_all_alerts_read()
    return jsonify({"success": True})


# ============================================================
# API — Configuration et controle
# ============================================================

@app.route("/api/config")
def api_config():
    """Recuperer la configuration."""
    return jsonify(get_config())


@app.route("/api/config", methods=["POST"])
def api_update_config():
    """Mettre a jour un parametre de configuration."""
    data = request.json
    cle = data.get("cle")
    valeur = data.get("valeur")
    if cle and valeur is not None:
        update_config(cle, str(valeur))
        return jsonify({"success": True})
    return jsonify({"success": False, "message": "Cle et valeur requises."}), 400


@app.route("/api/emergency", methods=["POST"])
def api_emergency():
    """Activer/desactiver l'arret d'urgence."""
    data = request.json or {}
    activate = data.get("activate", True)
    result = toggle_emergency_stop(activate)
    if activate:
        publish_command("cmd_pompe_ca", {"action": "pompe_ca", "etat": "OFF", "declencheur": "urgence"})
        publish_command("cmd_irrigation", {"action": "irrigation", "etat": "OFF", "declencheur": "urgence"})
    return jsonify(result)


@app.route("/api/irrigation", methods=["POST"])
def api_irrigation():
    """Activer/desactiver l'irrigation."""
    data = request.json or {}
    activate = data.get("activate", True)
    etat = "ON" if activate else "OFF"
    publish_command("cmd_irrigation", {"action": "irrigation", "etat": etat, "declencheur": "manuel"})
    return jsonify({"success": True, "etat": etat})


@app.route("/api/stats")
def api_stats():
    """Statistiques globales du systeme."""
    return jsonify(get_stats())


@app.route("/api/status")
def api_status():
    """Etat general du systeme."""
    config = get_config()
    return jsonify({
        "system_active": config.get("system_active", {}).get("valeur") == "1",
        "emergency_stop": config.get("emergency_stop", {}).get("valeur") == "1",
        "mqtt_connected": is_connected(),
        "live_sensors": get_live_data(),
    })


# ============================================================
# Demarrage
# ============================================================

if __name__ == "__main__":
    print("=" * 60)
    print("  Serre Tomate Intelligente — Backend")
    print("=" * 60)

    # Initialiser la base de donnees
    init_db()
    print("[DB] Base de donnees initialisee.")

    # Demarrer le client MQTT (non-bloquant)
    start_mqtt()

    # Demarrer Flask
    print(f"[WEB] Dashboard accessible sur http://localhost:{FLASK_PORT}")
    print("=" * 60)

    try:
        app.run(host=FLASK_HOST, port=FLASK_PORT, debug=FLASK_DEBUG)
    finally:
        stop_mqtt()
