"""
Moteur de decision pour la fertigation calcium.
Implemente les regles de securite SEC1-SEC9 definies dans le cahier des charges.
"""

from datetime import datetime, timedelta
from database import (
    get_config_value, get_fertigation_count_today,
    get_last_fertigation_time, get_latest_sensors,
    insert_fertigation, insert_alert, insert_detection
)
from config import (
    CA_MAX_DURATION_SEC, CA_MAX_PER_DAY,
    CA_COOLDOWN_HOURS, CA_MIN_RESERVOIR_PCT,
    BER_CONFIDENCE_THRESHOLD, LEAF_RECOMMENDATIONS
)


class SafetyCheckResult:
    """Resultat d'une verification de securite."""
    def __init__(self, passed, reason=""):
        self.passed = passed
        self.reason = reason

    def __bool__(self):
        return self.passed


def check_safety_rules():
    """
    Verifier toutes les regles de securite avant une injection Ca.
    Retourne un SafetyCheckResult.

    Regles verifiees :
        SEC4 : Niveau reservoir >= 20%
        SEC2 : Max 3 injections par 24h
        SEC3 : Cooldown de 4h entre injections
        SEC6/SEC7 : Arret d'urgence non active
        SEC9 : Validation manuelle (si activee)
    """
    # SEC6/SEC7 : Arret d'urgence
    emergency = get_config_value("emergency_stop")
    if emergency == "1":
        return SafetyCheckResult(False, "Arret d'urgence active. Injection impossible.")

    # Systeme actif
    system_active = get_config_value("system_active")
    if system_active == "0":
        return SafetyCheckResult(False, "Systeme en pause. Injection impossible.")

    # SEC4 : Niveau reservoir
    sensors = get_latest_sensors(limit=1)
    if sensors:
        reservoir = sensors[0].get("niveau_reservoir", 0)
        min_reservoir = float(get_config_value("ca_min_reservoir_pct") or CA_MIN_RESERVOIR_PCT)
        if reservoir < min_reservoir:
            return SafetyCheckResult(
                False,
                f"Niveau reservoir insuffisant : {reservoir:.1f}% (minimum {min_reservoir:.0f}%)"
            )
    else:
        return SafetyCheckResult(False, "Aucune donnee capteur disponible. Verifier la connexion ESP32.")

    # SEC2 : Max injections par jour
    count_today = get_fertigation_count_today()
    max_per_day = int(get_config_value("ca_max_per_day") or CA_MAX_PER_DAY)
    if count_today >= max_per_day:
        return SafetyCheckResult(
            False,
            f"Limite d'injections atteinte : {count_today}/{max_per_day} dans les dernieres 24h."
        )

    # SEC3 : Cooldown
    last_time_str = get_last_fertigation_time()
    if last_time_str:
        last_time = datetime.fromisoformat(last_time_str)
        cooldown_hours = float(get_config_value("ca_cooldown_hours") or CA_COOLDOWN_HOURS)
        next_allowed = last_time + timedelta(hours=cooldown_hours)
        now = datetime.now()
        if now < next_allowed:
            remaining = next_allowed - now
            hours_left = remaining.total_seconds() / 3600
            return SafetyCheckResult(
                False,
                f"Cooldown actif. Prochaine injection possible dans {hours_left:.1f}h."
            )

    # SEC9 : Validation manuelle
    manual_validation = get_config_value("manual_validation_required")
    if manual_validation == "1":
        return SafetyCheckResult(False, "Validation manuelle requise. Confirmez via le dashboard.")

    return SafetyCheckResult(True, "Toutes les conditions de securite sont remplies.")


def process_ber_detection(classe, confiance, image_path=None):
    """
    Traiter une detection BER.
    Si BER detecte au-dessus du seuil et securite OK -> declencher fertigation.
    Retourne un dict avec le resultat.
    """
    threshold = float(get_config_value("ber_confidence_threshold") or BER_CONFIDENCE_THRESHOLD)
    action_triggered = False
    result = {"classe": classe, "confiance": confiance, "action": None, "message": ""}

    # Enregistrer la detection
    detection_id = insert_detection("ber", classe, confiance, image_path)

    if classe == "BER" and confiance >= threshold:
        # Verifier securite
        safety = check_safety_rules()
        if safety:
            # Declencher fertigation
            duration = int(get_config_value("ca_max_duration_sec") or CA_MAX_DURATION_SEC)
            insert_fertigation(duration, "auto_ber", detection_id, "termine")
            action_triggered = True
            result["action"] = "fertigation_ca"
            result["message"] = f"BER detecte ({confiance*100:.1f}%). Fertigation Ca declenchee ({duration}s)."

            insert_alert("ber_fertigation", "critique",
                         f"BER detecte (confiance {confiance*100:.1f}%). "
                         f"Injection Ca automatique declenchee pour {duration}s.",
                         detection_id)
        else:
            result["action"] = "bloque"
            result["message"] = f"BER detecte ({confiance*100:.1f}%) mais injection bloquee : {safety.reason}"
            insert_fertigation(0, "auto_ber", detection_id, "bloque")
            insert_alert("ber_bloque", "avertissement",
                         f"BER detecte mais injection bloquee : {safety.reason}",
                         detection_id)
    elif classe == "BER" and confiance < threshold:
        result["message"] = f"BER detecte mais confiance insuffisante ({confiance*100:.1f}% < {threshold*100:.0f}%)."
        insert_alert("ber_faible", "info",
                     f"BER detecte avec confiance faible ({confiance*100:.1f}%). Aucune action.",
                     detection_id)
    else:
        result["message"] = f"Fruit sain detecte : {classe} ({confiance*100:.1f}%)."

    return result


def process_leaf_detection(classe, confiance, image_path=None):
    """
    Traiter une detection de maladie foliaire.
    Pas d'injection automatique — seulement alerte + recommandation.
    """
    detection_id = insert_detection("feuille", classe, confiance, image_path)
    recommendation = LEAF_RECOMMENDATIONS.get(classe, "Consulter un agronome.")

    result = {
        "classe": classe,
        "confiance": confiance,
        "recommendation": recommendation,
        "action": None
    }

    if classe != "Healthy":
        severite = "critique" if confiance >= 0.85 else "avertissement"
        insert_alert("maladie_feuille", severite,
                     f"Maladie detectee : {classe} (confiance {confiance*100:.1f}%). "
                     f"Recommandation : {recommendation}",
                     detection_id)
        result["message"] = f"Maladie detectee : {classe}. Recommandation emise."
    else:
        result["message"] = "Feuille saine detectee."

    return result


def trigger_manual_fertigation(duration_sec=None):
    """
    Declencher une injection Ca manuelle depuis le dashboard.
    Verifie les regles de securite avant execution.
    """
    if duration_sec is None:
        duration_sec = int(get_config_value("ca_max_duration_sec") or CA_MAX_DURATION_SEC)

    # Limiter la duree
    duration_sec = min(duration_sec, CA_MAX_DURATION_SEC)

    safety = check_safety_rules()
    if not safety:
        insert_alert("manual_bloque", "avertissement",
                     f"Injection manuelle refusee : {safety.reason}")
        return {"success": False, "message": safety.reason}

    insert_fertigation(duration_sec, "manuel", None, "termine")
    insert_alert("manual_fertigation", "info",
                 f"Injection Ca manuelle declenchee ({duration_sec}s).")

    return {"success": True, "message": f"Injection Ca manuelle executee ({duration_sec}s)."}


def toggle_emergency_stop(activate=True):
    """Activer ou desactiver l'arret d'urgence."""
    from database import update_config
    update_config("emergency_stop", "1" if activate else "0")
    status = "active" if activate else "desactive"
    insert_alert("urgence", "critique" if activate else "info",
                 f"Arret d'urgence {status}.")
    return {"success": True, "status": status}
