/*
 * HỆ THỐNG ĐÈN GIAO THÔNG THÍCH ỨNG THỜI GIAN THỰC (NHÓM 11)
 * FIRMWARE ĐIỀU KHIỂN ESP32 (4 CỤM ĐÈN + OLED SPI + MQTT + FSM NON-BLOCKING)
 * 
 * PHIÊN BẢN ĐÃ TỐI ƯU (BỎ ĐÈN ĐI BỘ - DỄ CẮM CHÂN 100%):
 * - Màn hình OLED SPI: D0(18), D1(23), RES(4), DC(16), CS(5)
 * - Pha 1 (Đông-Tây), cụm A: Đỏ(13), Vàng(15), Xanh(14)
 * - Pha 1 (Đông-Tây), cụm B: Đỏ(32), Vàng(33), Xanh(19)
 * - Pha 2 (Bắc-Nam), cụm A: Đỏ(25), Vàng(26), Xanh(27)
 * - Pha 2 (Bắc-Nam), cụm B: Đỏ(21), Vàng(22), Xanh(17)
 */

#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <SPI.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include "mqtt_secrets.h"

// --- 1. CẤU HÌNH WIFI & MQTT ---
const char* WIFI_SSID     = "201";       // Thay bằng tên Wi-Fi nhà/phòng bạn
const char* WIFI_PASSWORD = "46478405";          // Thay bằng mật khẩu Wi-Fi
const char* MQTT_SERVER   = "192.168.0.103";           // Địa chỉ IP của Laptop chạy Mosquitto Broker
const int   MQTT_PORT     = 1883;
const char* TOPIC_TIMING  = "traffic/sa_ban/timing";
const char* TOPIC_STATUS  = "traffic/sa_ban/status";
const char* TOPIC_PRIORITY = "traffic/sa_ban/priority";

// --- 2. CẤU HÌNH MÀN HÌNH OLED SPI 0.96 INCH (7 CHÂN) ---
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_MOSI   23  // Chân D1 trên OLED nối D23
#define OLED_CLK    18  // Chân D0 trên OLED nối D18
#define OLED_DC     16  // Chân DC trên OLED nối D16 (RX2)
#define OLED_CS      5  // Chân CS trên OLED nối D5
#define OLED_RESET   4  // Chân RES trên OLED nối D4

Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, OLED_MOSI, OLED_CLK, OLED_DC, OLED_RESET, OLED_CS);

// --- 3. ĐỊNH NGHĨA CHÂN GPIO CHO 4 CỤM ĐÈN XE ---
// Cụm A: Pha 1 (trục Đông-Tây)
#define PHASE1_A_RED     13  // Chân D13
#define PHASE1_A_YELLOW  15  // Chân D15
#define PHASE1_A_GREEN   14  // Chân D14

// Cụm B: Pha 1 (trục Đông-Tây)
#define PHASE1_B_RED     32  // Chân D32
#define PHASE1_B_YELLOW  33  // Chân D33
#define PHASE1_B_GREEN   19  // Chân D19

// Cụm A: Pha 2 (trục Bắc-Nam)
#define PHASE2_A_RED      25  // Chân D25
#define PHASE2_A_YELLOW   26  // Chân D26
#define PHASE2_A_GREEN    27  // Chân D27

// Cụm B: Pha 2 (trục Bắc-Nam)
#define PHASE2_B_RED      21  // Chân D21
#define PHASE2_B_YELLOW   22  // Chân D22
#define PHASE2_B_GREEN    17  // Chân D17 (TX2)

// --- 4. MÁY TRẠNG THÁI HỮU HẠN (FSM) & BỘ ĐỆM ĐÔI ---
enum TrafficState {
  STATE_PHASE1_GREEN,   // Đông-Tây Xanh, Bắc-Nam Đỏ
  STATE_PHASE1_YELLOW,  // Đông-Tây Vàng, Bắc-Nam Đỏ
  STATE_PHASE2_GREEN,   // Đông-Tây Đỏ, Bắc-Nam Xanh
  STATE_PHASE2_YELLOW   // Đông-Tây Đỏ, Bắc-Nam Vàng
};

TrafficState currentState = STATE_PHASE1_GREEN;

// Active Buffer: Đang chạy trong chu kỳ thực tế
int activeGreen1 = 15;
int activeGreen2 = 15;
int activeYellow = 3;

// Shadow Buffer: Nhận từ MQTT (chờ nạp)
int pendingGreen1 = 15;
int pendingGreen2 = 15;
int pendingYellow = 3;

// Biến lưu số xe đếm được từ AI
int currentN1 = 0;
int currentN2 = 0;
String activeMode = "FAILSAFE";
String pendingMode = "ADAPTIVE_AI";

// Yêu cầu ưu tiên chỉ áp dụng cho lượt xanh kế tiếp của đúng trục.
enum PriorityStage { PRIORITY_NONE, PRIORITY_QUEUED, PRIORITY_RUNNING, PRIORITY_COMPLETED };
PriorityStage priorityStage = PRIORITY_NONE;
int priorityAxis = 0;
String priorityId = "";
const int PRIORITY_GREEN_SECONDS = 40;

// Bộ đếm lùi thời gian bằng millis() (Non-blocking)
unsigned long previousMillis = 0;
int countdown = 0;

// Failsafe Watchdog: Quá 15s không có MQTT -> Chạy cố định
unsigned long lastMqttReceiveTime = 0;
const unsigned long FAILSAFE_TIMEOUT_MS = 15000;
unsigned long lastStatusPublishTime = 0;
const unsigned long STATUS_PUBLISH_INTERVAL_MS = 1000;

WiFiClient espClient;
PubSubClient client(espClient);

const char* getStateName() {
  switch (currentState) {
    case STATE_PHASE1_GREEN:  return "PHASE1_GREEN";
    case STATE_PHASE1_YELLOW: return "PHASE1_YELLOW";
    case STATE_PHASE2_GREEN:  return "PHASE2_GREEN";
    case STATE_PHASE2_YELLOW: return "PHASE2_YELLOW";
  }
  return "UNKNOWN";
}

const char* getPriorityStageName() {
  switch (priorityStage) {
    case PRIORITY_QUEUED: return "QUEUED";
    case PRIORITY_RUNNING: return "RUNNING";
    case PRIORITY_COMPLETED: return "COMPLETED";
    default: return "NONE";
  }
}

void publishStatus() {
  if (!client.connected()) return;

  StaticJsonDocument<512> doc;
  doc["state"] = getStateName();
  doc["phase"] = (currentState == STATE_PHASE1_GREEN || currentState == STATE_PHASE1_YELLOW) ? 1 : 2;
  doc["countdown"] = countdown;
  doc["activeGreen1"] = activeGreen1;
  doc["activeGreen2"] = activeGreen2;
  doc["activeYellow"] = activeYellow;
  doc["n1"] = currentN1;
  doc["n2"] = currentN2;
  doc["wifi"] = (WiFi.status() == WL_CONNECTED);
  doc["mqtt"] = client.connected();
  doc["mode"] = (priorityStage != PRIORITY_RUNNING && millis() - lastMqttReceiveTime > FAILSAFE_TIMEOUT_MS)
                    ? "FAILSAFE" : activeMode;
  doc["ip"] = WiFi.localIP().toString();
  doc["uptime"] = millis() / 1000;
  doc["priorityId"] = priorityId;
  doc["priorityAxis"] = priorityAxis;
  doc["priorityState"] = getPriorityStageName();

  char buffer[512];
  size_t length = serializeJson(doc, buffer, sizeof(buffer));
  client.publish(TOPIC_STATUS, buffer, length);
}

// --- HÀM BẬT/TẮT 4 CỤM ĐÈN ---
void setLights(bool p1a_r, bool p1a_y, bool p1a_g,
               bool p1b_r, bool p1b_y, bool p1b_g,
               bool p2a_r, bool p2a_y, bool p2a_g,
               bool p2b_r, bool p2b_y, bool p2b_g) {
  digitalWrite(PHASE1_A_RED, p1a_r);
  digitalWrite(PHASE1_A_YELLOW, p1a_y);
  digitalWrite(PHASE1_A_GREEN, p1a_g);

  digitalWrite(PHASE1_B_RED, p1b_r);
  digitalWrite(PHASE1_B_YELLOW, p1b_y);
  digitalWrite(PHASE1_B_GREEN, p1b_g);

  digitalWrite(PHASE2_A_RED, p2a_r);
  digitalWrite(PHASE2_A_YELLOW, p2a_y);
  digitalWrite(PHASE2_A_GREEN, p2a_g);

  digitalWrite(PHASE2_B_RED, p2b_r);
  digitalWrite(PHASE2_B_YELLOW, p2b_y);
  digitalWrite(PHASE2_B_GREEN, p2b_g);
}

// --- CẬP NHẬT GIAO DIỆN OLED RÕ NÉT (ĐÃ BỎ ĐI BỘ) ---
void updateOLED() {
  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);

  // Tiêu đề
  display.setTextSize(1);
  display.setCursor(4, 2);
  display.print(F("SMART TRAFFIC - NHOM11"));
  display.drawLine(0, 12, 128, 12, SSD1306_WHITE);

  // Chế độ hoạt động
  display.setCursor(4, 16);
  if (millis() - lastMqttReceiveTime > FAILSAFE_TIMEOUT_MS) {
    display.print(F("MODE: FAILSAFE (15s)"));
  } else {
    display.print("MODE: ");
    display.print(activeMode);
  }

  // Hiển thị trạng thái & đếm giây từng trục
  display.setCursor(4, 28);
  switch (currentState) {
    case STATE_PHASE1_GREEN:
      display.printf("DONG-TAY: XANH [%2ds]\n", countdown);
      display.setCursor(4, 40);
      display.printf("BAC-NAM :  DO  [%2ds]", countdown + activeYellow);
      break;
    case STATE_PHASE1_YELLOW:
      display.printf("DONG-TAY: VANG [%2ds]\n", countdown);
      display.setCursor(4, 40);
      display.printf("BAC-NAM :  DO  [%2ds]", countdown);
      break;
    case STATE_PHASE2_GREEN:
      display.printf("DONG-TAY:  DO  [%2ds]\n", countdown + activeYellow);
      display.setCursor(4, 40);
      display.printf("BAC-NAM : XANH [%2ds]", countdown);
      break;
    case STATE_PHASE2_YELLOW:
      display.printf("DONG-TAY:  DO  [%2ds]\n", countdown);
      display.setCursor(4, 40);
      display.printf("BAC-NAM : VANG [%2ds]", countdown);
      break;
  }

  // Dòng đáy: Số xe AI đếm được
  display.drawLine(0, 51, 128, 51, SSD1306_WHITE);
  display.setCursor(4, 54);
  display.printf("Xe AI: N1=%d | N2=%d", currentN1, currentN2);

  display.display();
}

// --- XỬ LÝ GÓI TIN MQTT TỪ BACKEND PYTHON ---
void mqttCallback(char* topic, byte* payload, unsigned int length) {
  String jsonStr;
  for (unsigned int i = 0; i < length; i++) {
    jsonStr += (char)payload[i];
  }

  if (String(topic) == TOPIC_PRIORITY) {
    StaticJsonDocument<192> command;
    if (deserializeJson(command, jsonStr)) return;

    String requestId = command["request_id"].as<String>();
    int axis = command["axis"] | 0;
    int duration = command["duration"] | 0;
    if (requestId.length() == 0 || requestId.length() > 32 ||
        (axis != 1 && axis != 2) || duration != PRIORITY_GREEN_SECONDS) return;

    // Gói trùng ID không được xếp thành lượt ưu tiên thứ hai.
    if (requestId == priorityId || priorityStage == PRIORITY_QUEUED ||
        priorityStage == PRIORITY_RUNNING) return;
    priorityId = requestId;
    priorityAxis = axis;
    priorityStage = PRIORITY_QUEUED;
    lastStatusPublishTime = 0;
    return;
  }

  if (String(topic) != TOPIC_TIMING) return;

  StaticJsonDocument<384> doc;
  DeserializationError error = deserializeJson(doc, jsonStr);
  if (!error) {
    pendingGreen1 = doc["green1"] | 15;
    pendingGreen2 = doc["green2"] | 15;
    pendingYellow = doc["yellow"] | 3;
    currentN1     = doc["n1"] | 0;
    currentN2     = doc["n2"] | 0;
    if (!doc["mode"].isNull()) {
      pendingMode = String((const char*)doc["mode"]);
    }
    lastMqttReceiveTime = millis();
  }
}

// --- KẾT NỐI WIFI & MQTT ---
void setupWiFi() {
  Serial.print("Ket noi WiFi: ");
  Serial.println(WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  int count = 0;
  while (WiFi.status() != WL_CONNECTED && count < 20) {
    delay(400);
    Serial.print(".");
    count++;
  }
  if (WiFi.status() == WL_CONNECTED) {
    Serial.println("\nWiFi OK! IP: ");
    Serial.println(WiFi.localIP());
  } else {
    Serial.println("\nChua ket noi WiFi -> Chay Failsafe.");
  }
}

void reconnectMQTT() {
  if (!client.connected() && WiFi.status() == WL_CONNECTED) {
    Serial.print("Dang ket noi MQTT... ");
    if (client.connect("ESP32_Traffic_Group11", MQTT_USERNAME, MQTT_PASSWORD)) {
      Serial.println("OK");
      client.subscribe(TOPIC_TIMING);
      client.subscribe(TOPIC_PRIORITY);
      Serial.print("Subscribed: ");
      Serial.println(TOPIC_TIMING);
    } else {
      Serial.print("LOI rc=");
      Serial.println(client.state());
    }
  }
}

void setup() {
  Serial.begin(115200);

  // Cấu hình chân đèn xe là ngõ ra OUTPUT
  pinMode(PHASE1_A_RED, OUTPUT); pinMode(PHASE1_A_YELLOW, OUTPUT); pinMode(PHASE1_A_GREEN, OUTPUT);
  pinMode(PHASE1_B_RED, OUTPUT); pinMode(PHASE1_B_YELLOW, OUTPUT); pinMode(PHASE1_B_GREEN, OUTPUT);
  pinMode(PHASE2_A_RED, OUTPUT); pinMode(PHASE2_A_YELLOW, OUTPUT); pinMode(PHASE2_A_GREEN, OUTPUT);
  pinMode(PHASE2_B_RED, OUTPUT); pinMode(PHASE2_B_YELLOW, OUTPUT); pinMode(PHASE2_B_GREEN, OUTPUT);

  // Khởi động OLED SPI
  if (display.begin(SSD1306_SWITCHCAPVCC)) {
    display.clearDisplay();
    display.display();
  }

  // Kết nối mạng
  setupWiFi();
  client.setBufferSize(512);
  client.setServer(MQTT_SERVER, MQTT_PORT);
  client.setCallback(mqttCallback);

  // Bắt đầu chu kỳ
  countdown = activeGreen1;
  previousMillis = millis();
}

void loop() {
  // Duy trì kết nối MQTT
  if (!client.connected()) {
    static unsigned long lastReconnect = 0;
    if (millis() - lastReconnect > 5000) {
      lastReconnect = millis();
      reconnectMQTT();
    }
  } else {
    client.loop();
  }

  if (millis() - lastStatusPublishTime >= STATUS_PUBLISH_INTERVAL_MS) {
    lastStatusPublishTime = millis();
    publishStatus();
  }

  // Khi mất MQTT quá lâu, thực sự quay về chu kỳ cố định.
  if (millis() - lastMqttReceiveTime > FAILSAFE_TIMEOUT_MS && activeMode != "FAILSAFE" &&
      priorityStage != PRIORITY_QUEUED && priorityStage != PRIORITY_RUNNING) {
    activeGreen1 = 15;
    activeGreen2 = 15;
    activeYellow = 3;
    pendingGreen1 = 15;
    pendingGreen2 = 15;
    pendingYellow = 3;
    activeMode = "FAILSAFE";
    pendingMode = "FAILSAFE";
  }

  // --- MÁY TRẠNG THÁI HỮU HẠN FSM (ĐẾM LÙI TỪNG GIÂY) ---
  unsigned long currentMillis = millis();
  if (currentMillis - previousMillis >= 1000) {
    previousMillis = currentMillis;
    countdown--;

    if (countdown <= 0) {
      switch (currentState) {
        case STATE_PHASE1_GREEN:
          currentState = STATE_PHASE1_YELLOW;
          countdown = activeYellow;
          if (priorityStage == PRIORITY_RUNNING && priorityAxis == 1) {
            priorityStage = PRIORITY_COMPLETED;
            activeMode = pendingMode;
            lastStatusPublishTime = 0;
          }
          break;

        case STATE_PHASE1_YELLOW:
          currentState = STATE_PHASE2_GREEN;
          countdown = activeGreen2;
          if (priorityStage == PRIORITY_QUEUED && priorityAxis == 2) {
            priorityStage = PRIORITY_RUNNING;
            activeGreen2 = PRIORITY_GREEN_SECONDS;
            activeMode = "EMERGENCY_P2";
            countdown = PRIORITY_GREEN_SECONDS;
            lastStatusPublishTime = 0;
          }
          break;

        case STATE_PHASE2_GREEN:
          currentState = STATE_PHASE2_YELLOW;
          countdown = activeYellow;
          if (priorityStage == PRIORITY_RUNNING && priorityAxis == 2) {
            priorityStage = PRIORITY_COMPLETED;
            activeMode = pendingMode;
            lastStatusPublishTime = 0;
          }
          break;

        case STATE_PHASE2_YELLOW:
          currentState = STATE_PHASE1_GREEN;
          // DOUBLE BUFFERING: Đổi sang thời gian mới nhất từ AI khi xong 1 vòng
          activeGreen1 = pendingGreen1;
          activeGreen2 = pendingGreen2;
          activeYellow = pendingYellow;
          activeMode = pendingMode;
          countdown = activeGreen1;
          if (priorityStage == PRIORITY_QUEUED && priorityAxis == 1) {
            priorityStage = PRIORITY_RUNNING;
            activeGreen1 = PRIORITY_GREEN_SECONDS;
            activeMode = "EMERGENCY_P1";
            countdown = PRIORITY_GREEN_SECONDS;
            lastStatusPublishTime = 0;
          }
          break;
      }
    }

    updateOLED();
  }

  // --- ĐIỀU KHIỂN CÁC ĐÈN THEO PHA ---
  switch (currentState) {
    case STATE_PHASE1_GREEN:
      // Đông-Tây: XANH | Bắc-Nam: ĐỎ
      setLights(LOW, LOW, HIGH,
                LOW, LOW, HIGH,
                HIGH, LOW, LOW,
                HIGH, LOW, LOW);
      break;

    case STATE_PHASE1_YELLOW:
      // Đông-Tây: VÀNG | Bắc-Nam: ĐỎ
      setLights(LOW, HIGH, LOW,
                LOW, HIGH, LOW,
                HIGH, LOW, LOW,
                HIGH, LOW, LOW);
      break;

    case STATE_PHASE2_GREEN:
      // Đông-Tây: ĐỎ | Bắc-Nam: XANH
      setLights(HIGH, LOW, LOW,
                HIGH, LOW, LOW,
                LOW, LOW, HIGH,
                LOW, LOW, HIGH);
      break;

    case STATE_PHASE2_YELLOW:
      // Đông-Tây: ĐỎ | Bắc-Nam: VÀNG
      setLights(HIGH, LOW, LOW,
                HIGH, LOW, LOW,
                LOW, HIGH, LOW,
                LOW, HIGH, LOW);
      break;
  }
}
