/*
 * ============================================================
 *  config.h — Configuration du firmware ESP32
 *  Serre Tomate Intelligente — PFE
 * ============================================================
 *
 *  Définitions des broches GPIO, intervalles de temps,
 *  paramètres du réservoir, et mode de fonctionnement.
 *
 *  Les broches correspondent au tableau 3.2 du rapport :
 *    DHT22           → GPIO 4
 *    Capteur sol     → GPIO 34 (ADC1_CH6)
 *    HC-SR04 Trig    → GPIO 5
 *    HC-SR04 Echo    → GPIO 18
 *    Relais pompe Ca → GPIO 26
 *    Relais irrigation → GPIO 27
 *    Relais électrovanne → GPIO 25
 *    Bouton urgence  → GPIO 33 (PULL_UP)
 * ============================================================
 */

#ifndef CONFIG_H
#define CONFIG_H

// ============================================================
//  MODE DE FONCTIONNEMENT
// ============================================================
//  Commenter la ligne suivante pour le mode PROTEUS (Serial)
//  Décommenter pour le mode RÉEL (WiFi + MQTT)
// ============================================================

// #define MODE_REAL_HARDWARE

// ============================================================
//  BROCHES GPIO — CAPTEURS
// ============================================================

#define PIN_DHT22         4       // DHT22 : température + humidité air
#define PIN_SOIL_ADC      34      // Capteur humidité sol (ADC1_CH6)
#define PIN_TRIG          5       // HC-SR04 : broche Trigger
#define PIN_ECHO          18      // HC-SR04 : broche Echo

// ============================================================
//  BROCHES GPIO — ACTIONNEURS (RELAIS)
// ============================================================

#define PIN_RELAY_CA      26      // Relais pompe doseuse calcium
#define PIN_RELAY_IRR     27      // Relais pompe irrigation
#define PIN_RELAY_EV      25      // Relais électrovanne

// ============================================================
//  BROCHES GPIO — INTERFACE
// ============================================================

#define PIN_BTN_STOP      33      // Bouton arrêt d'urgence (PULL_UP)

// ============================================================
//  INTERVALLES DE TEMPS (millisecondes)
// ============================================================

#define SENSOR_INTERVAL       5000    // Lecture capteurs : toutes les 5s
#define HEARTBEAT_INTERVAL    30000   // Heartbeat : toutes les 30s
#define DEBOUNCE_DELAY        300     // Anti-rebond bouton (ms)

// ============================================================
//  PARAMÈTRES DU RÉSERVOIR (HC-SR04)
// ============================================================
//  Le capteur mesure la distance entre le haut du réservoir
//  et la surface de l'eau.
//  - Distance courte → réservoir plein
//  - Distance longue → réservoir vide

#define RESERVOIR_HEIGHT_CM   30.0    // Hauteur totale du réservoir (cm)
#define RESERVOIR_MIN_DIST    3.0     // Distance min (réservoir plein)
#define RESERVOIR_MAX_DIST    28.0    // Distance max (réservoir vide)

// ============================================================
//  PARAMÈTRES CAPTEUR SOL
// ============================================================
//  ESP32 ADC : 12 bits → valeurs 0–4095
//  Capteur résistif : sec = valeur haute, humide = valeur basse

#define SOIL_DRY_VALUE        4095    // Valeur ADC sol sec
#define SOIL_WET_VALUE        0       // Valeur ADC sol humide

// ============================================================
//  COMMUNICATION SÉRIE
// ============================================================

#define SERIAL_BAUD           115200

// ============================================================
//  MQTT + WiFi (MODE RÉEL UNIQUEMENT)
// ============================================================

#ifdef MODE_REAL_HARDWARE
  #define WIFI_SSID           "Serre_WiFi"
  #define WIFI_PASS           "password123"
  #define MQTT_SERVER         "192.168.1.100"
  #define MQTT_PORT           1883
  #define MQTT_CLIENT_ID      "serre-esp32"

  // Topics MQTT (identiques à config.py du backend)
  #define TOPIC_DHT22         "serre/capteurs/dht22"
  #define TOPIC_SOL           "serre/capteurs/sol"
  #define TOPIC_RESERVOIR     "serre/capteurs/reservoir"
  #define TOPIC_URGENCE       "serre/capteurs/urgence"
  #define TOPIC_STATUS        "serre/status/esp32"
  #define TOPIC_CMD_POMPE_CA  "serre/commande/pompe_ca"
  #define TOPIC_CMD_IRRIGATION "serre/commande/irrigation"
  #define TOPIC_CMD_EV        "serre/commande/electrovanne"
#endif

#endif // CONFIG_H
