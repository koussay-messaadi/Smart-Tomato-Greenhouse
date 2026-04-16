/*
 * Serre Tomate Intelligente -- Firmware ESP32 (Version Wokwi)
 * PFE 2025-2026 -- Encadrante : Janet Fattah
 *
 * Version simplifiée pour simulation en ligne sur wokwi.com
 * Capteurs : DHT22, potentiomètre (sol), HC-SR04
 * Actionneurs : 3 LEDs (pompe Ca, irrigation, électrovanne)
 * Interface : Serial Monitor (JSON)
 */

#include <DHT.h>
#include <ArduinoJson.h>

// ===================== BROCHES GPIO =====================
#define PIN_DHT22       4     // DHT22 data
#define PIN_SOIL_ADC    34    // Potentiomètre = humidité sol
#define PIN_TRIG        5     // HC-SR04 trigger
#define PIN_ECHO        18    // HC-SR04 echo
#define PIN_LED_CA      26    // LED rouge = pompe calcium
#define PIN_LED_IRR     27    // LED verte = pompe irrigation
#define PIN_LED_EV      25    // LED bleue = électrovanne
#define PIN_BTN_STOP    33    // Bouton arrêt urgence

// ===================== CONSTANTES =======================
#define SENSOR_INTERVAL     5000   // Lecture capteurs toutes les 5s
#define HEARTBEAT_INTERVAL  30000  // Heartbeat toutes les 30s
#define RESERVOIR_MIN_DIST  3.0    // cm (plein)
#define RESERVOIR_MAX_DIST  28.0   // cm (vide)
#define DEBOUNCE_DELAY      300    // ms

// ===================== OBJETS ===========================
DHT dht(PIN_DHT22, DHT22);

// ===================== ÉTAT =============================
bool pompeCaActive = false;
bool pompeIrrActive = false;
bool electrovanneActive = false;
bool emergencyStop = false;

unsigned long pompeCaStart = 0;
unsigned long pompeCaDuration = 0;
unsigned long lastSensorRead = 0;
unsigned long lastHeartbeat = 0;
unsigned long lastBtnPress = 0;

// ===================== SETUP ============================
void setup() {
  Serial.begin(115200);
  delay(500);

  // Capteurs
  dht.begin();
  pinMode(PIN_SOIL_ADC, INPUT);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  digitalWrite(PIN_TRIG, LOW);

  // Actionneurs (LEDs)
  pinMode(PIN_LED_CA, OUTPUT);
  pinMode(PIN_LED_IRR, OUTPUT);
  pinMode(PIN_LED_EV, OUTPUT);
  digitalWrite(PIN_LED_CA, LOW);
  digitalWrite(PIN_LED_IRR, LOW);
  digitalWrite(PIN_LED_EV, LOW);

  // Bouton urgence
  pinMode(PIN_BTN_STOP, INPUT_PULLUP);

  Serial.println("================================================");
  Serial.println("  SERRE TOMATE INTELLIGENTE -- ESP32");
  Serial.println("  Firmware v1.0 -- Simulation Wokwi");
  Serial.println("================================================");
  Serial.println("[OK] Capteurs et actionneurs initialises.");
  Serial.println("[OK] Envoyez des commandes JSON dans le Serial.");
  Serial.println("================================================");
  Serial.println();
  Serial.println("Commandes disponibles :");
  Serial.println("  {\"action\":\"pompe_ca\",\"etat\":\"ON\",\"duree_sec\":10}");
  Serial.println("  {\"action\":\"irrigation\",\"etat\":\"ON\"}");
  Serial.println("  {\"action\":\"electrovanne\",\"etat\":\"ON\"}");
  Serial.println("  {\"action\":\"urgence\",\"activate\":true}");
  Serial.println();
}

// ===================== LOOP =============================
void loop() {
  unsigned long now = millis();

  // 1. Bouton urgence
  if (digitalRead(PIN_BTN_STOP) == LOW && !emergencyStop) {
    if (now - lastBtnPress > DEBOUNCE_DELAY) {
      lastBtnPress = now;
      activerArretUrgence();
    }
  }

  // 2. Auto-arrêt pompe Ca
  if (pompeCaActive && pompeCaDuration > 0) {
    if (now - pompeCaStart >= pompeCaDuration) {
      Serial.println("[AUTO] Duree pompe Ca ecoulee.");
      setPompeCa(false);
    }
  }

  // 3. Lecture capteurs toutes les 5s
  if (now - lastSensorRead >= SENSOR_INTERVAL) {
    lastSensorRead = now;
    envoyerCapteurs();
  }

  // 4. Heartbeat toutes les 30s
  if (now - lastHeartbeat >= HEARTBEAT_INTERVAL) {
    lastHeartbeat = now;
    StaticJsonDocument<128> doc;
    doc["type"] = "heartbeat";
    doc["uptime"] = now / 1000;
    doc["emergency"] = emergencyStop;
    String out; serializeJson(doc, out);
    Serial.println(out);
  }

  // 5. Commandes série
  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    line.trim();
    if (line.length() > 0) traiterCommande(line);
  }

  delay(100);
}

// ===================== CAPTEURS =========================

float lireDistance() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  long d = pulseIn(PIN_ECHO, HIGH, 30000);
  if (d == 0) return -1.0;
  return d * 0.034 / 2.0;
}

void envoyerCapteurs() {
  float temp = dht.readTemperature();
  float humAir = dht.readHumidity();

  int rawSol = analogRead(PIN_SOIL_ADC);
  float humSol = ((4095.0 - rawSol) / 4095.0) * 100.0;

  float dist = lireDistance();
  float reservoir = -1;
  if (dist >= 0) {
    reservoir = ((RESERVOIR_MAX_DIST - dist) / (RESERVOIR_MAX_DIST - RESERVOIR_MIN_DIST)) * 100.0;
    if (reservoir < 0) reservoir = 0;
    if (reservoir > 100) reservoir = 100;
  }

  StaticJsonDocument<384> doc;
  doc["type"] = "capteurs";
  doc["temperature"] = isnan(temp) ? -1 : round(temp * 10.0) / 10.0;
  doc["humidite_air"] = isnan(humAir) ? -1 : round(humAir * 10.0) / 10.0;
  doc["humidite_sol"] = round(humSol * 10.0) / 10.0;
  doc["niveau_reservoir"] = round(reservoir * 10.0) / 10.0;
  doc["urgence"] = emergencyStop;
  doc["pompe_ca"] = pompeCaActive;
  doc["irrigation"] = pompeIrrActive;
  doc["electrovanne"] = electrovanneActive;
  doc["uptime_sec"] = millis() / 1000;

  String out; serializeJson(doc, out);
  Serial.println(out);
}

// ===================== ACTIONNEURS ======================

void setPompeCa(bool on) {
  if (on && emergencyStop) {
    Serial.println("{\"status\":\"pompe_ca_BLOQUE\",\"raison\":\"arret_urgence\"}");
    return;
  }
  pompeCaActive = on;
  digitalWrite(PIN_LED_CA, on ? HIGH : LOW);
  Serial.println(on ? "{\"status\":\"pompe_ca_ON\"}" : "{\"status\":\"pompe_ca_OFF\"}");
}

void setIrrigation(bool on) {
  if (on && emergencyStop) {
    Serial.println("{\"status\":\"irrigation_BLOQUE\",\"raison\":\"arret_urgence\"}");
    return;
  }
  pompeIrrActive = on;
  digitalWrite(PIN_LED_IRR, on ? HIGH : LOW);
  Serial.println(on ? "{\"status\":\"irrigation_ON\"}" : "{\"status\":\"irrigation_OFF\"}");
}

void setElectrovanne(bool on) {
  if (on && emergencyStop) {
    Serial.println("{\"status\":\"electrovanne_BLOQUE\",\"raison\":\"arret_urgence\"}");
    return;
  }
  electrovanneActive = on;
  digitalWrite(PIN_LED_EV, on ? HIGH : LOW);
  Serial.println(on ? "{\"status\":\"electrovanne_ON\"}" : "{\"status\":\"electrovanne_OFF\"}");
}

void activerArretUrgence() {
  emergencyStop = true;
  pompeCaActive = false; pompeIrrActive = false; electrovanneActive = false;
  pompeCaDuration = 0;
  digitalWrite(PIN_LED_CA, LOW);
  digitalWrite(PIN_LED_IRR, LOW);
  digitalWrite(PIN_LED_EV, LOW);
  Serial.println("{\"type\":\"urgence\",\"urgence\":true,\"message\":\"ARRET URGENCE -- Tout coupe!\"}");
}

// ===================== COMMANDES ========================

void traiterCommande(String line) {
  StaticJsonDocument<256> doc;
  if (deserializeJson(doc, line)) {
    Serial.println("{\"error\":\"JSON invalide\"}");
    return;
  }
  const char* action = doc["action"];
  if (!action) { Serial.println("{\"error\":\"champ action manquant\"}"); return; }

  if (strcmp(action, "pompe_ca") == 0) {
    const char* etat = doc["etat"] | "OFF";
    if (strcmp(etat, "ON") == 0) {
      int duree = doc["duree_sec"] | 60;
      pompeCaStart = millis();
      pompeCaDuration = duree * 1000UL;
      setPompeCa(true);
      Serial.print("{\"info\":\"Pompe Ca ON pour "); Serial.print(duree); Serial.println(" sec\"}");
    } else { setPompeCa(false); }
  }
  else if (strcmp(action, "irrigation") == 0) {
    const char* etat = doc["etat"] | "OFF";
    setIrrigation(strcmp(etat, "ON") == 0);
  }
  else if (strcmp(action, "electrovanne") == 0) {
    const char* etat = doc["etat"] | "OFF";
    setElectrovanne(strcmp(etat, "ON") == 0);
  }
  else if (strcmp(action, "urgence") == 0) {
    bool activate = doc["activate"] | true;
    if (activate) { activerArretUrgence(); }
    else {
      emergencyStop = false;
      Serial.println("{\"type\":\"urgence\",\"urgence\":false,\"message\":\"Urgence desactivee\"}");
    }
  }
  else {
    Serial.print("{\"error\":\"action inconnue: "); Serial.print(action); Serial.println("\"}");
  }
}
