/*
 * ============================================================
 *  serre_esp32.ino — Firmware principal ESP32
 *  Serre Tomate Intelligente — PFE
 * ============================================================
 *
 *  Ce firmware gère le noeud IoT ESP32 qui :
 *    1. Lit les capteurs (DHT22, humidité sol, HC-SR04)
 *    2. Commande les actionneurs (pompe Ca, irrigation, électrovanne)
 *    3. Gère l'arrêt d'urgence (bouton physique)
 *    4. Communique les données :
 *       - Mode PROTEUS  : via Serial (Virtual Terminal)
 *       - Mode RÉEL     : via WiFi + MQTT (Mosquitto sur RPi)
 *
 *  Compatibilité :
 *    - Proteus 9 (simulation)
 *    - Matériel réel ESP32 DevKit V1
 *
 *  Commandes acceptées (JSON via Serial) :
 *    {"action":"pompe_ca","etat":"ON","duree_sec":60}
 *    {"action":"pompe_ca","etat":"OFF"}
 *    {"action":"irrigation","etat":"ON"}
 *    {"action":"irrigation","etat":"OFF"}
 *    {"action":"electrovanne","etat":"ON"}
 *    {"action":"electrovanne","etat":"OFF"}
 *    {"action":"urgence","activate":true}
 *    {"action":"urgence","activate":false}
 *
 *  Auteur : [Étudiant] — Encadrante : Janet Fattah
 * ============================================================
 */

#include <ArduinoJson.h>
#include "config.h"
#include "capteurs.h"
#include "actionneurs.h"

// ============================================================
//  Mode réel : WiFi + MQTT (décommenté dans config.h)
// ============================================================

#ifdef MODE_REAL_HARDWARE
  #include <WiFi.h>
  #include <PubSubClient.h>

  WiFiClient espClient;
  PubSubClient mqtt(espClient);
#endif

// ============================================================
//  Variables de timing
// ============================================================

unsigned long lastSensorRead = 0;    // Dernière lecture capteurs
unsigned long lastHeartbeat = 0;     // Dernier heartbeat

// ============================================================
//  SETUP
// ============================================================

void setup() {
  // Initialiser la communication série
  Serial.begin(SERIAL_BAUD);
  delay(1000);

  // Bannière de démarrage
  Serial.println();
  Serial.println("================================================");
  Serial.println("  SERRE TOMATE INTELLIGENTE — ESP32");
  Serial.println("  Firmware v1.0 — PFE 2026");
  Serial.println("================================================");

  #ifdef MODE_REAL_HARDWARE
    Serial.println("[MODE] Materiel reel (WiFi + MQTT)");
    setupWiFi();
    setupMQTT();
  #else
    Serial.println("[MODE] Simulation Proteus (Serial uniquement)");
    Serial.println("[INFO] Les donnees sont envoyees sur le port serie.");
    Serial.println("[INFO] Envoyez des commandes JSON pour controler");
    Serial.println("       les actionneurs.");
  #endif

  Serial.println();

  // Initialiser les modules
  Serial.println("[INIT] Initialisation des capteurs...");
  initCapteurs();

  Serial.println("[INIT] Initialisation des actionneurs...");
  initActionneurs();

  Serial.println();
  Serial.println("[OK] ===== SYSTEME PRET =====");
  Serial.println("[OK] Lecture capteurs toutes les 5 secondes.");
  Serial.println("[OK] Heartbeat toutes les 30 secondes.");
  Serial.println("================================================");
  Serial.println();
}

// ============================================================
//  LOOP — Boucle principale
// ============================================================

void loop() {
  unsigned long now = millis();

  // ---- 1. Vérifier le bouton d'arrêt d'urgence ----
  verifierBoutonUrgence();

  // ---- 2. Vérifier si la pompe Ca doit s'arrêter ----
  verifierDureePompe();

  // ---- 3. Lire et envoyer les données capteurs ----
  if (now - lastSensorRead >= SENSOR_INTERVAL) {
    lastSensorRead = now;
    envoyerDonneesCapteurs();
  }

  // ---- 4. Envoyer le heartbeat ----
  if (now - lastHeartbeat >= HEARTBEAT_INTERVAL) {
    lastHeartbeat = now;
    envoyerHeartbeat();
  }

  // ---- 5. Écouter les commandes entrantes ----
  lireCommandesSerial();

  #ifdef MODE_REAL_HARDWARE
    mqtt.loop();
  #endif

  // Petite pause pour ne pas surcharger le CPU
  delay(100);
}

// ============================================================
//  Envoi des données capteurs
// ============================================================

void envoyerDonneesCapteurs() {
  // Lire tous les capteurs
  float temp      = lireTemperature();
  float humAir    = lireHumiditeAir();
  float humSol    = lireHumiditeSol();
  float reservoir = lireNiveauReservoir();

  // Arrondir à 1 décimale
  if (temp > -1)      temp      = ((int)(temp * 10)) / 10.0;
  if (humAir > -1)    humAir    = ((int)(humAir * 10)) / 10.0;
  if (humSol > -1)    humSol    = ((int)(humSol * 10)) / 10.0;
  if (reservoir > -1) reservoir = ((int)(reservoir * 10)) / 10.0;

  // Construire le JSON
  StaticJsonDocument<384> doc;
  doc["type"]              = "capteurs";
  doc["temperature"]       = temp;
  doc["humidite_air"]      = humAir;
  doc["humidite_sol"]      = humSol;
  doc["niveau_reservoir"]  = reservoir;
  doc["urgence"]           = emergencyStop;
  doc["pompe_ca"]          = pompeCaActive;
  doc["irrigation"]        = pompeIrrActive;
  doc["electrovanne"]      = electrovanneActive;
  doc["uptime_sec"]        = millis() / 1000;

  // Envoyer sur le port série (visible dans Virtual Terminal Proteus)
  String output;
  serializeJson(doc, output);
  Serial.println(output);

  // En mode réel, envoyer aussi via MQTT
  #ifdef MODE_REAL_HARDWARE
    envoyerCapteursMQTT(temp, humAir, humSol, reservoir);
  #endif
}

// ============================================================
//  Heartbeat — signe de vie toutes les 30s
// ============================================================

void envoyerHeartbeat() {
  StaticJsonDocument<128> doc;
  doc["type"]      = "heartbeat";
  doc["uptime"]    = millis() / 1000;
  doc["emergency"] = emergencyStop;
  doc["pompe_ca"]  = pompeCaActive;
  doc["irrigation"]= pompeIrrActive;

  String output;
  serializeJson(doc, output);
  Serial.println(output);

  #ifdef MODE_REAL_HARDWARE
    mqtt.publish(TOPIC_STATUS, output.c_str());
  #endif
}

// ============================================================
//  Réception et traitement des commandes (via Serial)
// ============================================================
//
//  Format JSON attendu :
//    {"action":"pompe_ca","etat":"ON","duree_sec":60}
//    {"action":"irrigation","etat":"OFF"}
//    {"action":"urgence","activate":true}

void lireCommandesSerial() {
  if (!Serial.available()) return;

  String line = Serial.readStringUntil('\n');
  line.trim();

  if (line.length() == 0) return;

  // Parser le JSON
  StaticJsonDocument<256> doc;
  DeserializationError err = deserializeJson(doc, line);

  if (err) {
    Serial.print("{\"error\":\"JSON invalide\",\"detail\":\"");
    Serial.print(err.c_str());
    Serial.println("\"}");
    return;
  }

  // Extraire l'action
  const char* action = doc["action"];
  if (!action) {
    Serial.println("{\"error\":\"Champ 'action' manquant\"}");
    return;
  }

  // --- Pompe calcium ---
  if (strcmp(action, "pompe_ca") == 0) {
    const char* etat = doc["etat"] | "OFF";
    if (strcmp(etat, "ON") == 0) {
      int duree = doc["duree_sec"] | 60;  // 60s par défaut
      activerPompeCa(duree);
    } else {
      desactiverPompeCa();
    }
  }

  // --- Irrigation ---
  else if (strcmp(action, "irrigation") == 0) {
    const char* etat = doc["etat"] | "OFF";
    if (strcmp(etat, "ON") == 0) {
      activerIrrigation();
    } else {
      desactiverIrrigation();
    }
  }

  // --- Électrovanne ---
  else if (strcmp(action, "electrovanne") == 0) {
    const char* etat = doc["etat"] | "OFF";
    if (strcmp(etat, "ON") == 0) {
      activerElectrovanne();
    } else {
      desactiverElectrovanne();
    }
  }

  // --- Arrêt d'urgence ---
  else if (strcmp(action, "urgence") == 0) {
    bool activate = doc["activate"] | true;
    if (activate) {
      activerArretUrgence();
    } else {
      desactiverArretUrgence();
    }
  }

  // --- Action inconnue ---
  else {
    Serial.print("{\"error\":\"Action inconnue\",\"action\":\"");
    Serial.print(action);
    Serial.println("\"}");
  }
}

// ============================================================
//  MODE RÉEL — WiFi + MQTT
// ============================================================

#ifdef MODE_REAL_HARDWARE

void setupWiFi() {
  Serial.print("[WIFI] Connexion a ");
  Serial.print(WIFI_SSID);

  WiFi.begin(WIFI_SSID, WIFI_PASS);

  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 30) {
    delay(500);
    Serial.print(".");
    attempts++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.println(" OK!");
    Serial.print("[WIFI] Adresse IP : ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println(" ECHEC!");
    Serial.println("[WIFI] Impossible de se connecter. Mode Serial actif.");
  }
}

// Callback MQTT — réception de commandes du Raspberry Pi
void mqttCallback(char* topic, byte* payload, unsigned int length) {
  // Convertir le payload en String
  String message = "";
  for (unsigned int i = 0; i < length; i++) {
    message += (char)payload[i];
  }

  Serial.print("[MQTT] Message recu sur ");
  Serial.print(topic);
  Serial.print(" : ");
  Serial.println(message);

  // Parser le JSON
  StaticJsonDocument<256> doc;
  DeserializationError err = deserializeJson(doc, message);
  if (err) return;

  const char* action = doc["action"];
  if (!action) return;

  // Traiter la commande (même logique que Serial)
  if (strcmp(action, "pompe_ca") == 0) {
    const char* etat = doc["etat"] | "OFF";
    if (strcmp(etat, "ON") == 0) {
      int duree = doc["duree_sec"] | 60;
      activerPompeCa(duree);
    } else {
      desactiverPompeCa();
    }
  }
  else if (strcmp(action, "irrigation") == 0) {
    const char* etat = doc["etat"] | "OFF";
    if (strcmp(etat, "ON") == 0) activerIrrigation();
    else desactiverIrrigation();
  }
  else if (strcmp(action, "electrovanne") == 0) {
    const char* etat = doc["etat"] | "OFF";
    if (strcmp(etat, "ON") == 0) activerElectrovanne();
    else desactiverElectrovanne();
  }
}

void setupMQTT() {
  mqtt.setServer(MQTT_SERVER, MQTT_PORT);
  mqtt.setCallback(mqttCallback);

  Serial.print("[MQTT] Connexion au broker ");
  Serial.print(MQTT_SERVER);
  Serial.print(":");
  Serial.print(MQTT_PORT);
  Serial.print("...");

  if (mqtt.connect(MQTT_CLIENT_ID)) {
    Serial.println(" OK!");
    // S'abonner aux topics de commande
    mqtt.subscribe(TOPIC_CMD_POMPE_CA);
    mqtt.subscribe(TOPIC_CMD_IRRIGATION);
    mqtt.subscribe(TOPIC_CMD_EV);
    Serial.println("[MQTT] Abonne aux topics de commande.");
  } else {
    Serial.print(" ECHEC! Code: ");
    Serial.println(mqtt.state());
  }
}

void envoyerCapteursMQTT(float temp, float humAir, float humSol, float reservoir) {
  if (!mqtt.connected()) return;

  StaticJsonDocument<128> doc;

  // DHT22
  doc.clear();
  doc["temperature"] = temp;
  doc["humidite"] = humAir;
  String dht_json;
  serializeJson(doc, dht_json);
  mqtt.publish(TOPIC_DHT22, dht_json.c_str());

  // Sol
  doc.clear();
  doc["humidite_sol"] = humSol;
  String sol_json;
  serializeJson(doc, sol_json);
  mqtt.publish(TOPIC_SOL, sol_json.c_str());

  // Réservoir
  doc.clear();
  doc["niveau"] = reservoir;
  String res_json;
  serializeJson(doc, res_json);
  mqtt.publish(TOPIC_RESERVOIR, res_json.c_str());
}

#endif // MODE_REAL_HARDWARE
