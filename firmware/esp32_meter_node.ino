/*
 * Smart Energy Meter Edge Node Firmware (ESP32-WROOM-32)
 *
 * Hardware Connections:
 * - ZMPT101B AC Voltage Sensor  -> GPIO 34 (ADC1_CH6, Wi-Fi safe)
 * - SCT-013-030 Current Clamp   -> GPIO 35 (ADC1_CH7, Wi-Fi safe, 1.65V mid-rail bias)
 * - 16x2 I2C LCD (0x27)         -> SDA: GPIO 21, SCL: GPIO 22
 *
 * Sampling:
 * - 2 kHz (500 us period) over 10 full 50 Hz mains cycles = 400 samples / 200 ms window.
 */

#include <WiFi.h>
#include <PubSubClient.h>
#include <Wire.h>
#include <LiquidCrystal_I2C.h>
#include <math.h>

const char* WIFI_SSID = "YOUR_WIFI_SSID";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";
const char* MQTT_HOST = "192.168.1.100";
const int MQTT_PORT   = 1883;
const char* MQTT_TOPIC = "campus/meter/telemetry";

const int VOLTAGE_PIN = 34;
const int CURRENT_PIN = 35;
const int SAMPLES = 400;
const unsigned long SAMPLE_PERIOD_US = 500; // 2 kHz

const float ADC_MID_RAIL = 2048.0f;
const float V_CAL = 350.0f / 2048.0f;
const float I_CAL = 30.0f / 2048.0f;

WiFiClient espClient;
PubSubClient mqttClient(espClient);
LiquidCrystal_I2C lcd(0x27, 16, 2);

double total_kwh = 0.0;

void reconnectMQTT() {
  while (!mqttClient.connected()) {
    if (mqttClient.connect("ESP32_SmartMeter_Node")) {
      break;
    }
    delay(1000);
  }
}

void setup() {
  Serial.begin(115200);
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);

  Wire.begin(21, 22);
  lcd.init();
  lcd.backlight();
  lcd.setCursor(0, 0);
  lcd.print("Smart Meter Init");

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
  }

  mqttClient.setServer(MQTT_HOST, MQTT_PORT);
  lcd.clear();
  lcd.print("WiFi Connected");
  delay(800);
}

void loop() {
  if (!mqttClient.connected()) {
    reconnectMQTT();
  }
  mqttClient.loop();

  double sum_v2 = 0.0;
  double sum_i2 = 0.0;
  double sum_p  = 0.0;

  for (int n = 0; n < SAMPLES; n++) {
    unsigned long t_start = micros();

    float v_inst = (analogRead(VOLTAGE_PIN) - ADC_MID_RAIL) * V_CAL;
    float i_inst = (analogRead(CURRENT_PIN) - ADC_MID_RAIL) * I_CAL;

    sum_v2 += (double)v_inst * v_inst;
    sum_i2 += (double)i_inst * i_inst;
    sum_p  += (double)v_inst * i_inst;

    while (micros() - t_start < SAMPLE_PERIOD_US) {
      // Wait for next 500 us sampling tick
    }
  }

  float v_rms = sqrt(sum_v2 / SAMPLES);
  float i_rms = sqrt(sum_i2 / SAMPLES);
  float active_power = (float)(sum_p / SAMPLES);
  float apparent_power = v_rms * i_rms;
  float pf = (apparent_power > 0.1f) ? constrain(active_power / apparent_power, 0.0f, 1.0f) : 0.0f;

  // Integrate active power over 200 ms window into kWh
  total_kwh += ((double)active_power / 1000.0) * (0.2 / 3600.0);

  lcd.setCursor(0, 0);
  lcd.printf("V:%5.1f P:%5.0fW", v_rms, active_power);
  lcd.setCursor(0, 1);
  lcd.printf("I:%4.2fA PF:%4.2f ", i_rms, pf);

  char payload[180];
  snprintf(
      payload,
      sizeof(payload),
      "{"v_rms":%.2f,"i_rms":%.3f,"pf":%.3f,"active_power_w":%.2f,"total_kwh":%.5f}",
      v_rms,
      i_rms,
      pf,
      active_power,
      total_kwh
  );
  mqttClient.publish(MQTT_TOPIC, payload);
}
