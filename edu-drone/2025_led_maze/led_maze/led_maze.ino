#include <Adafruit_NeoPixel.h>
#include <esp_system.h>
#include <WiFi.h>
#include <ESPAsyncWebServer.h>
#include <SPIFFS.h>
#include <ArduinoJson.h>

#include "Arduino.h"

#define SPEAKER_PIN 15
// オリジナルのゴール音（周波数）
float notes[] = {
  523, 659, 784, 987, 0, 880, 784, 659, 0, 1046 // C5 E5 G5 B5 ー A5 G5 E5 ー C6
};

// 音符の長さ（ミリ秒）
int durations[] = {
  200, 200, 200, 300, 100, 200, 200, 300, 100, 400
};

const int pwmFreq = 2000;
const int pwmResolution = 8;

#define PIN 5
#define NUMPIXELS 64
int cou, a, led[24], b, num, l;
const char ssid[] = "ラジコン";
const char pass[] = "12345678";
const IPAddress ip(192, 0, 0, 0);
const IPAddress subnet(255, 255, 255, 0);

const int ledPin0 = 14;
const int ledPin1 = 4;
const int ledPin2 = 12;
const int ledPin3 = 13;
int num_now = 0;
int num_was = 0;
int num_st = 0;
int num_go = 0;
int num_sl = 0;
AsyncWebServer server(80);
StaticJsonDocument<512> doc;

#define LED_PIN 25

uint8_t led_status;

Adafruit_NeoPixel pixels(NUMPIXELS, PIN, NEO_GRB + NEO_KHZ800);

void stop() {
  ledcWrite(0, 0);
  ledcWrite(1, 0);
  ledcWrite(2, 0);
  ledcWrite(3, 0);
  Serial.println("緊急停止");
  for (int i = 0; i < sizeof(notes) / sizeof(notes[0]); i++) {
    if (notes[i] == 0) {
      ledcWriteTone(0, 0); // 休符
    } else {
      ledcWriteTone(0, notes[i]);
    }

    delay(durations[i]);
    ledcWriteTone(0, 0);
    delay(30);
  }
  
}

void blinkGoal() {
  for (int i = 0; i < 10; i++) {
    pixels.setPixelColor(num_now, pixels.Color(100, 0, 100));
    pixels.show();
    delay(300);
    pixels.setPixelColor(num_now, pixels.Color(0, 0, 0));
    pixels.show();
    delay(300);
  }
  // 点滅後、開始位置とゴール位置を再表示
  pixels.setPixelColor(num_st, pixels.Color(0, 100, 0));
  pixels.setPixelColor(num_go, pixels.Color(100, 0, 0));
  pixels.show();
  Serial.println("ゴール到達！点滅完了");
}

void setup() {

  //onngaku
  ledcSetup(0, pwmFreq, pwmResolution);
  ledcAttachPin(SPEAKER_PIN, 0);
  //onngaku
  pixels.begin();
  pixels.clear();
  pixels.show();
  led[0] = 0;
  led[1] = 0;
  led[2] = 0;
  led[3] = 0;
  led[4] = 0;
  led[5] = 0;
  led[6] = 0;
  led[7] = 0;
  led[8] = 0;
  led[9] = 0;
  led[10] = 0;
  led[11] = 0;
  led[12] = 0;
  led[13] = 0;
  led[14] = 0;
  led[15] = 0;
  led[16] = 0;
  led[17] = 0;
  led[18] = 0;
  led[19] = 0;
  led[20] = 0;
  led[21] = 0;
  led[22] = 0;
  led[23] = 0;
  num = 0;
  ledcSetup(0, 12800, 8);
  ledcAttachPin(ledPin0, 0);
  ledcSetup(1, 12800, 8);
  ledcAttachPin(ledPin1, 1);
  ledcSetup(2, 12800, 8);
  ledcAttachPin(ledPin2, 2);
  ledcSetup(3, 12800, 8);
  ledcAttachPin(ledPin3, 3);

  cou = 0;
  a = 0;
  Serial.begin(115200);

  pinMode(LED_PIN, OUTPUT);

  if (!SPIFFS.begin(true)) {
    Serial.println("An Error has occurred while mounting SPIFFS");
    return;
  }

  WiFi.softAP(ssid, pass);
  delay(100);
  WiFi.softAPConfig(ip, ip, subnet);

  IPAddress myIP = WiFi.softAPIP();
  Serial.print("SSID: ");
  Serial.println(ssid);
  Serial.print("AP IP address: ");
  Serial.println(myIP);

  server.on("/", HTTP_GET, [](AsyncWebServerRequest *request) {
    request->send(SPIFFS, "/index.html");
  });

  server.on("/style.css", HTTP_GET, [](AsyncWebServerRequest *request) {
    request->send(SPIFFS, "/style.css", "text/css");
  });

  server.on("/post_test", HTTP_POST, [](AsyncWebServerRequest *request) {}, NULL,
    [](AsyncWebServerRequest *request, uint8_t *data, size_t len, size_t index, size_t total) {
      String resjson = "";
      for (size_t i = 0; i < len; i++) {
        resjson.concat(char(data[i]));
      }

      Serial.println(resjson);
      DeserializationError error = deserializeJson(doc, resjson);
      if (error) {
        Serial.println("deserializeJson() failed");
        request->send(400);
      } else {
        led_status = doc["LED_STATUS"];
        if (led_status < 5 || led_status == 17) {
          led[num] = led_status;
          num++;
        }
        if (led_status == 14) {
          for (int i = 0; i < 24; i++) {
            led[i] = 0;
          }
          num = 0;
        }
        if (led_status == 15) {
          Serial.println("実行します");
        }
        request->send(200);
      }
    });

  server.begin();
  Serial.println("Server start!");
}

void loop() {
  if (led_status == 16) {
    srand(esp_random());
    num_st = rand() % 64 + 1;
    num_was = 1;
    num_now = num_st;
    num_go = rand() % 64 + 1;
    if (num_st == num_go) {
      num_go = rand() % 64 + 1;
    }
    pixels.setPixelColor(num_st, pixels.Color(0, 100, 0));
    pixels.setPixelColor(num_go, pixels.Color(100, 0, 0));
    pixels.show();
    led_status = 0;
    Serial.printf("開始位置: %d, ゴール位置: %d\n", num_st, num_go);
  }
  if (led_status == 15) {
    Serial.println("実行します");
    for (l = 0; l < num; l++) {
      if (num_now == num_go) {
        blinkGoal();
        stop();
        break;
      }
      if (num_was == 2) {
        pixels.setPixelColor(num_now, 0);
      }
      Serial.printf("コマンド %d: %d\n", l, led[l]);
      switch (led[l]) {
        case 1: // 右
          Serial.print("右\n");
          if (num_now == 7 || num_now == 15 || num_now == 23 || num_now == 31 || num_now == 39 || num_now == 47 || num_now == 55 || num_now == 63) {
            num_now = num_now;
            Serial.println("壁にぶつかるのでそのままキープ");
          } else {
            num_sl = num_now;
            num_now = num_now + 1;
            Serial.println("壁にぶつからないので右へ");
          }
          Serial.println(num_now);
          pixels.setPixelColor(num_now, pixels.Color(100, 0, 100));
          pixels.show();
          if (num_st == num_sl) {
            pixels.setPixelColor(num_st, pixels.Color(0, 100, 0));
            pixels.show();
          }
          if (num_go == num_sl) {
            pixels.setPixelColor(num_go, pixels.Color(100, 0, 0));
            pixels.show();
          }
          num_was = 2;
          delay(2000);
          break;
        case 2: // 左
          Serial.print("左\n");
          if (num_now == 0 || num_now == 8 || num_now == 16 || num_now == 24 || num_now == 32 || num_now == 40 || num_now == 48 || num_now == 56) {
            num_now = num_now;
            Serial.println("壁にぶつかるのでそのままキープ");
          } else {
            num_sl = num_now;
            num_now = num_now - 1;
            Serial.println("壁にぶつからないので左へ");
          }
          Serial.println(num_now);
          pixels.setPixelColor(num_now, pixels.Color(100, 0, 100));
          pixels.show();
          if (num_st == num_sl) {
            pixels.setPixelColor(num_st, pixels.Color(0, 100, 0));
            pixels.show();
          }
          if (num_go == num_sl) {
            pixels.setPixelColor(num_go, pixels.Color(100, 0, 0));
            pixels.show();
          }
          num_was = 2;
          delay(2000);
          break;
        case 3: // 前
          Serial.print("前\n");
          if (num_now <= 7) {
            num_now = num_now;
            Serial.println("壁にぶつかるのでそのままキープ");
          } else {
            num_sl = num_now;
            num_now = num_now - 8;
            Serial.println("壁にぶつからないので前へ");
          }
          Serial.println(num_now);
          pixels.setPixelColor(num_now, pixels.Color(100, 0, 100));
          pixels.show();
          if (num_st == num_sl) {
            pixels.setPixelColor(num_st, pixels.Color(0, 100, 0));
            pixels.show();
          }
          if (num_go == num_sl) {
            pixels.setPixelColor(num_go, pixels.Color(100, 0, 0));
            pixels.show();
          }
          num_was = 2;
          delay(2000);
          break;
        case 4: // 後
          Serial.print("後\n");
          if (num_now >= 56) {
            num_now = num_now;
            Serial.println("壁にぶつかるのでそのままキープ");
          } else {
            num_sl = num_now;
            num_now = num_now + 8;
            Serial.println("壁にぶつからないので後ろへ");
          }
          Serial.println(num_now);
          pixels.setPixelColor(num_now, pixels.Color(100, 0, 100));
          pixels.show();
          if (num_st == num_sl) {
            pixels.setPixelColor(num_st, pixels.Color(0, 100, 0));
            pixels.show();
          }
          if (num_go == num_sl) {
            pixels.setPixelColor(num_go, pixels.Color(100, 0, 0));
            pixels.show();
          }
          num_was = 2;
          delay(2000);
          break;
        case 17: // if ゴールなら停止
          Serial.println("if ゴールなら停止");
          if (num_now == num_go) {
            blinkGoal();
            stop();
            break;
          }
          Serial.println("ゴールではないので続行");
          continue;
        default:
          Serial.println("不明なコマンド: " + String(led[l]));
          break;
      }
      led_status = 0;
    }
  } else {
    delay(1000);
  }
}
