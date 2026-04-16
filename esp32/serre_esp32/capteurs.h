/*
 * ============================================================
 *  capteurs.h — Module de lecture des capteurs
 *  Serre Tomate Intelligente — PFE
 * ============================================================
 *
 *  Capteurs gérés :
 *    1. DHT22       → Température (°C) + Humidité air (%)
 *    2. Capteur sol  → Humidité sol (%) via ADC
 *    3. HC-SR04     → Niveau réservoir (%) via ultrasons
 *
 *  Toutes les fonctions retournent -1.0 en cas d'erreur.
 * ============================================================
 */

#ifndef CAPTEURS_H
#define CAPTEURS_H

#include <DHT.h>
#include "config.h"

// ============================================================
//  Instance DHT22
// ============================================================

DHT dht(PIN_DHT22, DHT22);

// ============================================================
//  Initialisation des capteurs
// ============================================================

void initCapteurs() {
  // DHT22
  dht.begin();

  // Capteur humidité sol (entrée analogique)
  pinMode(PIN_SOIL_ADC, INPUT);

  // HC-SR04
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  digitalWrite(PIN_TRIG, LOW);

  Serial.println("[CAPTEURS] Initialises.");
}

// ============================================================
//  Lecture DHT22 — Température (°C)
// ============================================================

float lireTemperature() {
  float t = dht.readTemperature();
  if (isnan(t)) {
    Serial.println("[CAPTEURS] Erreur lecture temperature DHT22.");
    return -1.0;
  }
  return t;
}

// ============================================================
//  Lecture DHT22 — Humidité air (%)
// ============================================================

float lireHumiditeAir() {
  float h = dht.readHumidity();
  if (isnan(h)) {
    Serial.println("[CAPTEURS] Erreur lecture humidite DHT22.");
    return -1.0;
  }
  return h;
}

// ============================================================
//  Lecture capteur humidité sol (%)
// ============================================================
//  Le capteur résistif renvoie une tension analogique :
//    - Valeur haute (4095) → sol sec
//    - Valeur basse (0)    → sol humide
//  On convertit en pourcentage (0% = sec, 100% = saturé)

float lireHumiditeSol() {
  int raw = analogRead(PIN_SOIL_ADC);

  // Conversion linéaire inversée : sec(4095)→0%, humide(0)→100%
  float pct = ((float)(SOIL_DRY_VALUE - raw) / (float)(SOIL_DRY_VALUE - SOIL_WET_VALUE)) * 100.0;

  // Limiter entre 0 et 100
  if (pct < 0.0) pct = 0.0;
  if (pct > 100.0) pct = 100.0;

  return pct;
}

// ============================================================
//  Lecture HC-SR04 — Niveau réservoir (%)
// ============================================================
//  Le capteur ultrason mesure la distance entre le capteur
//  (fixé en haut du réservoir) et la surface de l'eau.
//
//  distance courte → beaucoup d'eau → réservoir plein
//  distance longue → peu d'eau     → réservoir vide
//
//  Formule :
//    niveau(%) = (MAX_DIST - distance) / (MAX_DIST - MIN_DIST) * 100

float lireNiveauReservoir() {
  // Envoyer une impulsion de 10µs sur Trigger
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  // Mesurer la durée de l'écho (timeout = 30ms ≈ 5m max)
  long duree = pulseIn(PIN_ECHO, HIGH, 30000);

  if (duree == 0) {
    Serial.println("[CAPTEURS] Erreur HC-SR04 : pas d'echo.");
    return -1.0;
  }

  // Convertir en distance (cm)
  //   vitesse du son ≈ 340 m/s = 0.034 cm/µs
  //   distance = durée × 0.034 / 2 (aller-retour)
  float distance_cm = duree * 0.034 / 2.0;

  // Convertir en pourcentage de remplissage
  float pct = ((RESERVOIR_MAX_DIST - distance_cm) /
               (RESERVOIR_MAX_DIST - RESERVOIR_MIN_DIST)) * 100.0;

  // Limiter entre 0 et 100
  if (pct < 0.0) pct = 0.0;
  if (pct > 100.0) pct = 100.0;

  return pct;
}

#endif // CAPTEURS_H
