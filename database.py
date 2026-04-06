"""
Gestion de la base de donnees SQLite.
5 tables : detections, fertigations, mesures_capteurs, alertes, configuration.
"""

import sqlite3
import os
from datetime import datetime
from config import DB_PATH


def get_db():
    """Creer une connexion a la base de donnees SQLite."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Initialiser la base de donnees avec le schema complet."""
    conn = get_db()
    cursor = conn.cursor()

    cursor.executescript("""
        CREATE TABLE IF NOT EXISTS detections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            type TEXT NOT NULL CHECK(type IN ('ber', 'feuille')),
            classe TEXT NOT NULL,
            confiance REAL NOT NULL,
            image_path TEXT,
            action_declenchee INTEGER DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS fertigations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            duree_sec INTEGER NOT NULL,
            declencheur TEXT NOT NULL CHECK(declencheur IN ('auto_ber', 'manuel')),
            detection_id INTEGER,
            statut TEXT DEFAULT 'termine' CHECK(statut IN ('en_cours', 'termine', 'echoue', 'bloque')),
            FOREIGN KEY (detection_id) REFERENCES detections(id)
        );

        CREATE TABLE IF NOT EXISTS mesures_capteurs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            temperature REAL,
            humidite_air REAL,
            humidite_sol REAL,
            niveau_reservoir REAL
        );

        CREATE TABLE IF NOT EXISTS alertes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            type TEXT NOT NULL,
            severite TEXT NOT NULL CHECK(severite IN ('info', 'avertissement', 'critique')),
            message TEXT NOT NULL,
            detection_id INTEGER,
            lue INTEGER DEFAULT 0,
            FOREIGN KEY (detection_id) REFERENCES detections(id)
        );

        CREATE TABLE IF NOT EXISTS configuration (
            cle TEXT PRIMARY KEY,
            valeur TEXT NOT NULL,
            description TEXT
        );
    """)

    # Inserer la configuration par defaut si elle n'existe pas
    defaults = [
        ("ca_max_duration_sec", "60", "Duree maximale d'une injection Ca (secondes)"),
        ("ca_max_per_day", "3", "Nombre maximal d'injections par jour"),
        ("ca_cooldown_hours", "4", "Temps minimum entre 2 injections (heures)"),
        ("ca_min_reservoir_pct", "20", "Niveau minimum reservoir pour injection (%)"),
        ("ber_confidence_threshold", "0.75", "Seuil de confiance BER pour declencher injection"),
        ("capture_interval_sec", "600", "Intervalle de capture images (secondes)"),
        ("system_active", "1", "Systeme actif (1) ou en pause (0)"),
        ("manual_validation_required", "0", "Validation manuelle avant injection (0=non, 1=oui)"),
        ("emergency_stop", "0", "Arret d'urgence (0=normal, 1=arret)"),
    ]
    for cle, valeur, desc in defaults:
        cursor.execute(
            "INSERT OR IGNORE INTO configuration (cle, valeur, description) VALUES (?, ?, ?)",
            (cle, valeur, desc)
        )

    conn.commit()
    conn.close()


# --- Fonctions de lecture ---

def get_latest_sensors(limit=1):
    """Recuperer les dernieres mesures capteurs."""
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM mesures_capteurs ORDER BY timestamp DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_detections(limit=20, detection_type=None):
    """Recuperer les dernieres detections IA."""
    conn = get_db()
    if detection_type:
        rows = conn.execute(
            "SELECT * FROM detections WHERE type=? ORDER BY timestamp DESC LIMIT ?",
            (detection_type, limit)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM detections ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_fertigations(limit=20):
    """Recuperer les derniers evenements de fertigation."""
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM fertigations ORDER BY timestamp DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_alerts(limit=30, unread_only=False):
    """Recuperer les alertes."""
    conn = get_db()
    if unread_only:
        rows = conn.execute(
            "SELECT * FROM alertes WHERE lue=0 ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM alertes ORDER BY timestamp DESC LIMIT ?", (limit,)
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_config():
    """Recuperer toute la configuration."""
    conn = get_db()
    rows = conn.execute("SELECT cle, valeur, description FROM configuration").fetchall()
    conn.close()
    return {r["cle"]: {"valeur": r["valeur"], "description": r["description"]} for r in rows}


def get_config_value(cle):
    """Recuperer une valeur de configuration."""
    conn = get_db()
    row = conn.execute("SELECT valeur FROM configuration WHERE cle=?", (cle,)).fetchone()
    conn.close()
    return row["valeur"] if row else None


# --- Fonctions d'ecriture ---

def insert_sensor_data(temperature, humidite_air, humidite_sol, niveau_reservoir):
    """Inserer une mesure capteur."""
    conn = get_db()
    conn.execute(
        "INSERT INTO mesures_capteurs (temperature, humidite_air, humidite_sol, niveau_reservoir) VALUES (?, ?, ?, ?)",
        (temperature, humidite_air, humidite_sol, niveau_reservoir)
    )
    conn.commit()
    conn.close()


def insert_detection(detection_type, classe, confiance, image_path=None, action_declenchee=False):
    """Inserer une detection IA. Retourne l'ID de la detection."""
    conn = get_db()
    cursor = conn.execute(
        "INSERT INTO detections (type, classe, confiance, image_path, action_declenchee) VALUES (?, ?, ?, ?, ?)",
        (detection_type, classe, confiance, image_path, int(action_declenchee))
    )
    detection_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return detection_id


def insert_fertigation(duree_sec, declencheur, detection_id=None, statut="termine"):
    """Inserer un evenement de fertigation."""
    conn = get_db()
    conn.execute(
        "INSERT INTO fertigations (duree_sec, declencheur, detection_id, statut) VALUES (?, ?, ?, ?)",
        (duree_sec, declencheur, detection_id, statut)
    )
    conn.commit()
    conn.close()


def insert_alert(alert_type, severite, message, detection_id=None):
    """Inserer une alerte."""
    conn = get_db()
    conn.execute(
        "INSERT INTO alertes (type, severite, message, detection_id) VALUES (?, ?, ?, ?)",
        (alert_type, severite, message, detection_id)
    )
    conn.commit()
    conn.close()


def mark_alert_read(alert_id):
    """Marquer une alerte comme lue."""
    conn = get_db()
    conn.execute("UPDATE alertes SET lue=1 WHERE id=?", (alert_id,))
    conn.commit()
    conn.close()


def mark_all_alerts_read():
    """Marquer toutes les alertes comme lues."""
    conn = get_db()
    conn.execute("UPDATE alertes SET lue=1 WHERE lue=0")
    conn.commit()
    conn.close()


def update_config(cle, valeur):
    """Mettre a jour une valeur de configuration."""
    conn = get_db()
    conn.execute("UPDATE configuration SET valeur=? WHERE cle=?", (valeur, cle))
    conn.commit()
    conn.close()


def get_fertigation_count_today():
    """Compter le nombre de fertigations dans les dernieres 24h."""
    conn = get_db()
    row = conn.execute(
        "SELECT COUNT(*) as count FROM fertigations WHERE timestamp >= datetime('now', '-1 day') AND statut='termine'"
    ).fetchone()
    conn.close()
    return row["count"]


def get_last_fertigation_time():
    """Recuperer l'horodatage de la derniere fertigation."""
    conn = get_db()
    row = conn.execute(
        "SELECT timestamp FROM fertigations WHERE statut='termine' ORDER BY timestamp DESC LIMIT 1"
    ).fetchone()
    conn.close()
    return row["timestamp"] if row else None


def get_sensor_history(hours=24):
    """Recuperer l'historique des capteurs sur N heures."""
    conn = get_db()
    rows = conn.execute(
        "SELECT * FROM mesures_capteurs WHERE timestamp >= datetime('now', ? || ' hours') ORDER BY timestamp ASC",
        (f"-{hours}",)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_stats():
    """Recuperer les statistiques globales du systeme."""
    conn = get_db()
    stats = {}
    stats["total_detections"] = conn.execute("SELECT COUNT(*) as c FROM detections").fetchone()["c"]
    stats["total_ber"] = conn.execute("SELECT COUNT(*) as c FROM detections WHERE type='ber' AND classe='BER'").fetchone()["c"]
    stats["total_maladies"] = conn.execute("SELECT COUNT(*) as c FROM detections WHERE type='feuille' AND classe!='Healthy'").fetchone()["c"]
    stats["total_fertigations"] = conn.execute("SELECT COUNT(*) as c FROM fertigations WHERE statut='termine'").fetchone()["c"]
    stats["alertes_non_lues"] = conn.execute("SELECT COUNT(*) as c FROM alertes WHERE lue=0").fetchone()["c"]
    stats["fertigations_24h"] = get_fertigation_count_today()
    conn.close()
    return stats
