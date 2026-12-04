/*
 * TEST TOÀN BỘ PHẦN CỨNG (4 CỤM ĐÈN + OLED SPI) - NHÓM 11
 * Mục đích: Kiểm tra từng bóng LED và màn hình OLED để đảm bảo cắm đúng 100%.
 */

#include <SPI.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// --- CẤU HÌNH OLED SPI ---
#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 64
#define OLED_MOSI   23  // D1
#define OLED_CLK    18  // D0
#define OLED_DC     16  // DC
#define OLED_CS      5  // CS
#define OLED_RESET   4  // RES

Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, OLED_MOSI, OLED_CLK, OLED_DC, OLED_RESET, OLED_CS);

// --- CHÂN 4 CỤM ĐÈN: PHA 1 ĐÔNG-TÂY, PHA 2 BẮC-NAM ---
#define PHASE1_A_RED     13
#define PHASE1_A_YELLOW  15
#define PHASE1_A_GREEN   14

#define PHASE1_B_RED     32
#define PHASE1_B_YELLOW  33
#define PHASE1_B_GREEN   19

#define PHASE2_A_RED      25
#define PHASE2_A_YELLOW   26
#define PHASE2_A_GREEN    27

#define PHASE2_B_RED      21
#define PHASE2_B_YELLOW   22
#define PHASE2_B_GREEN    17

void tatHet() {
  digitalWrite(PHASE1_A_RED, LOW); digitalWrite(PHASE1_A_YELLOW, LOW); digitalWrite(PHASE1_A_GREEN, LOW);
  digitalWrite(PHASE1_B_RED, LOW); digitalWrite(PHASE1_B_YELLOW, LOW); digitalWrite(PHASE1_B_GREEN, LOW);
  digitalWrite(PHASE2_A_RED, LOW);  digitalWrite(PHASE2_A_YELLOW, LOW);  digitalWrite(PHASE2_A_GREEN, LOW);
  digitalWrite(PHASE2_B_RED, LOW);  digitalWrite(PHASE2_B_YELLOW, LOW);  digitalWrite(PHASE2_B_GREEN, LOW);
}

void setup() {
  Serial.begin(115200);
  Serial.println("=== BAT DAU TEST PHAN CUNG ===");

  pinMode(PHASE1_A_RED, OUTPUT); pinMode(PHASE1_A_YELLOW, OUTPUT); pinMode(PHASE1_A_GREEN, OUTPUT);
  pinMode(PHASE1_B_RED, OUTPUT); pinMode(PHASE1_B_YELLOW, OUTPUT); pinMode(PHASE1_B_GREEN, OUTPUT);
  pinMode(PHASE2_A_RED, OUTPUT);  pinMode(PHASE2_A_YELLOW, OUTPUT);  pinMode(PHASE2_A_GREEN, OUTPUT);
  pinMode(PHASE2_B_RED, OUTPUT);  pinMode(PHASE2_B_YELLOW, OUTPUT);  pinMode(PHASE2_B_GREEN, OUTPUT);

  tatHet();

  // Test OLED
  if (display.begin(SSD1306_SWITCHCAPVCC)) {
    display.clearDisplay();
    display.setTextColor(SSD1306_WHITE);
    display.setTextSize(1);
    display.setCursor(10, 15);
    display.println(F("SMART TRAFFIC SYSTEM"));
    display.setCursor(20, 32);
    display.println(F("TEST HARDWARE OK!"));
    display.setCursor(35, 48);
    display.println(F("NHOM 11"));
    display.display();
  }
}

void loop() {
  // 1. Test lần lượt từng cụm đèn theo pha
  Serial.println("1. Test Pha 1 Cum A (Dong-Tay): Do -> Vang -> Xanh");
  tatHet(); digitalWrite(PHASE1_A_RED, HIGH); delay(600);
  tatHet(); digitalWrite(PHASE1_A_YELLOW, HIGH); delay(600);
  tatHet(); digitalWrite(PHASE1_A_GREEN, HIGH); delay(600);

  Serial.println("2. Test Pha 1 Cum B (Dong-Tay): Do -> Vang -> Xanh");
  tatHet(); digitalWrite(PHASE1_B_RED, HIGH); delay(600);
  tatHet(); digitalWrite(PHASE1_B_YELLOW, HIGH); delay(600);
  tatHet(); digitalWrite(PHASE1_B_GREEN, HIGH); delay(600);

  Serial.println("3. Test Pha 2 Cum A (Bac-Nam): Do -> Vang -> Xanh");
  tatHet(); digitalWrite(PHASE2_A_RED, HIGH); delay(600);
  tatHet(); digitalWrite(PHASE2_A_YELLOW, HIGH); delay(600);
  tatHet(); digitalWrite(PHASE2_A_GREEN, HIGH); delay(600);

  Serial.println("4. Test Pha 2 Cum B (Bac-Nam): Do -> Vang -> Xanh");
  tatHet(); digitalWrite(PHASE2_B_RED, HIGH); delay(600);
  tatHet(); digitalWrite(PHASE2_B_YELLOW, HIGH); delay(600);
  tatHet(); digitalWrite(PHASE2_B_GREEN, HIGH); delay(600);

  // 2. Sáng toàn bộ đèn cùng lúc trong 2 giây
  Serial.println("5. BAT TAT CA CAC BONG DEN");
  digitalWrite(PHASE1_A_RED, HIGH); digitalWrite(PHASE1_A_YELLOW, HIGH); digitalWrite(PHASE1_A_GREEN, HIGH);
  digitalWrite(PHASE1_B_RED, HIGH); digitalWrite(PHASE1_B_YELLOW, HIGH); digitalWrite(PHASE1_B_GREEN, HIGH);
  digitalWrite(PHASE2_A_RED, HIGH);  digitalWrite(PHASE2_A_YELLOW, HIGH);  digitalWrite(PHASE2_A_GREEN, HIGH);
  digitalWrite(PHASE2_B_RED, HIGH);  digitalWrite(PHASE2_B_YELLOW, HIGH);  digitalWrite(PHASE2_B_GREEN, HIGH);
  delay(2000);

  tatHet();
  delay(1000);
}
