/*
 * ============================================================
 *  actionneurs.h — Module de commande des actionneurs
 *  Serre Tomate Intelligente — PFE
 * ============================================================
 *
 *  Actionneurs gérés :
 *    1. Pompe doseuse calcium  (GPIO 26, via relais)
 *    2. Pompe irrigation       (GPIO 27, via relais)
 *    3. Électrovanne           (GPIO 25, via relais)
 *    4. Bouton arrêt urgence   (GPIO 33, INPUT_PULLUP)
 *
 *  Fonctionnalités :
 *    - Activation/désactivation de chaque actionneur
 *    - Minuterie automatique pour la pompe Ca (durée limitée)
 *    - Arrêt d'urgence : coupe tout immédiatement
 *    - Suivi d'état pour reporting JSON
 * ============================================================
 */

#ifndef ACTIONNEURS_H
#define ACTIONNEURS_H

#include "config.h"

// ============================================================
//  Variables d'état
// ============================================================

bool pompeCaActive = false;          // État pompe calcium
bool pompeIrrActive = false;         // État pompe irrigation
bool electrovanneActive = false;     // État électrovanne
bool emergencyStop = false;          // État arrêt d'urgence

unsigned long pompeCaStartTime = 0;  // Début de l'injection Ca
unsigned long pompeCaDuration = 0;   // Durée prévue (ms)

unsigned long lastBtnPress = 0;      // Anti-rebond bouton

// ============================================================
//  Initialisation des actionneurs
// ============================================================

void initActionneurs() {
  // Sorties relais
  pinMode(PIN_RELAY_CA, OUTPUT);
  pinMode(PIN_RELAY_IRR, OUTPUT);
  pinMode(PIN_RELAY_EV, OUTPUT);

  // Bouton arrêt urgence (tiré au VCC, actif LOW)
  pinMode(PIN_BTN_STOP, INPUT_PULLUP);

  // Tout éteint au démarrage
  digitalWrite(PIN_RELAY_CA, LOW);
  digitalWrite(PIN_RELAY_IRR, LOW);
  digitalWrite(PIN_RELAY_EV, LOW);

  Serial.println("[ACTIONNEURS] Initialises. Tout OFF.");
}

// ============================================================
//  Pompe doseuse Calcium
// ============================================================

void activerPompeCa(unsigned long duree_sec) {
  if (emergencyStop) {
    Serial.println("{\"status\":\"pompe_ca_BLOQUE\",\"raison\":\"arret_urgence\"}");
    return;
  }

  digitalWrite(PIN_RELAY_CA, HIGH);
  pompeCaActive = true;
  pompeCaStartTime = millis();
  pompeCaDuration = duree_sec * 1000UL;

  Serial.print("{\"status\":\"pompe_ca_ON\",\"duree_sec\":");
  Serial.print(duree_sec);
  Serial.println("}");
}

void desactiverPompeCa() {
  digitalWrite(PIN_RELAY_CA, LOW);
  pompeCaActive = false;
  pompeCaDuration = 0;
  Serial.println("{\"status\":\"pompe_ca_OFF\"}");
}

// Vérifier si la durée de la pompe Ca est écoulée (appelé dans loop)
void verifierDureePompe() {
  if (pompeCaActive && pompeCaDuration > 0) {
    if (millis() - pompeCaStartTime >= pompeCaDuration) {
      Serial.println("[ACTIONNEURS] Duree pompe Ca ecoulee. Arret automatique.");
      desactiverPompeCa();
    }
  }
}

// ============================================================
//  Pompe irrigation
// ============================================================

void activerIrrigation() {
  if (emergencyStop) {
    Serial.println("{\"status\":\"irrigation_BLOQUE\",\"raison\":\"arret_urgence\"}");
    return;
  }

  digitalWrite(PIN_RELAY_IRR, HIGH);
  pompeIrrActive = true;
  Serial.println("{\"status\":\"irrigation_ON\"}");
}

void desactiverIrrigation() {
  digitalWrite(PIN_RELAY_IRR, LOW);
  pompeIrrActive = false;
  Serial.println("{\"status\":\"irrigation_OFF\"}");
}

// ============================================================
//  Électrovanne
// ============================================================

void activerElectrovanne() {
  if (emergencyStop) {
    Serial.println("{\"status\":\"electrovanne_BLOQUE\",\"raison\":\"arret_urgence\"}");
    return;
  }

  digitalWrite(PIN_RELAY_EV, HIGH);
  electrovanneActive = true;
  Serial.println("{\"status\":\"electrovanne_ON\"}");
}

void desactiverElectrovanne() {
  digitalWrite(PIN_RELAY_EV, LOW);
  electrovanneActive = false;
  Serial.println("{\"status\":\"electrovanne_OFF\"}");
}

// ============================================================
//  Arrêt d'urgence
// ============================================================

void activerArretUrgence() {
  emergencyStop = true;

  // Couper immédiatement TOUS les actionneurs
  digitalWrite(PIN_RELAY_CA, LOW);
  pompeCaActive = false;
  pompeCaDuration = 0;

  digitalWrite(PIN_RELAY_IRR, LOW);
  pompeIrrActive = false;

  digitalWrite(PIN_RELAY_EV, LOW);
  electrovanneActive = false;

  Serial.println("{\"type\":\"urgence\",\"urgence\":true,\"message\":\"ARRET URGENCE ACTIVE - Tout coupe\"}");
}

void desactiverArretUrgence() {
  emergencyStop = false;
  Serial.println("{\"type\":\"urgence\",\"urgence\":false,\"message\":\"Arret urgence desactive - Systeme pret\"}");
}

// ============================================================
//  Vérifier le bouton d'arrêt d'urgence (avec anti-rebond)
// ============================================================

bool verifierBoutonUrgence() {
  // Le bouton est en INPUT_PULLUP : normalement HIGH, appuyé = LOW
  if (digitalRead(PIN_BTN_STOP) == LOW) {
    // Anti-rebond
    if (millis() - lastBtnPress > DEBOUNCE_DELAY) {
      lastBtnPress = millis();

      if (!emergencyStop) {
        activerArretUrgence();
        return true;
      }
    }
  }
  return false;
}

#endif // ACTIONNEURS_H
