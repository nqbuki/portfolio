#include <WiFi.h>
#include "ESPAsyncWebServer.h"
#include "SPIFFS.h"
#include <ArduinoJson.h>
int cou,a,val[10],b;
const char ssid[] = "EDU-DRONE";
const char pass[] = "12345678";       // パスワードは8文字以上
const IPAddress ip(10,19,45,45);
const IPAddress subnet(255,255,255,0);

const int ledPin0 = 14;
const int ledPin1 = 4;
const int ledPin2 = 12;
const int ledPin3 = 13;

AsyncWebServer server(80);            // ポート設定
         // ポート設定

// Jsonオブジェクトの初期化
StaticJsonDocument<512> doc;

#define LED_PIN 25

uint8_t led_status;  //LEDの状態制御用変数

void stop(){
    ledcWrite(0, 0);
    ledcWrite(1, 0);
    ledcWrite(2, 0);
    ledcWrite(3, 0);
    Serial.print("緊急停止");
}
void setup()
{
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

  pinMode(LED_PIN, OUTPUT); // GPIO25を出力設定に

  // SPIFFSのセットアップ
  if(!SPIFFS.begin(true)){
    Serial.println("An Error has occurred while mounting SPIFFS");
    return;
  }
  
  WiFi.softAP(ssid, pass);           // SSIDとパスの設定
  delay(100);                        // このdelayを入れないと失敗する場合がある
  WiFi.softAPConfig(ip, ip, subnet); // IPアドレス、ゲートウェイ、サブネットマスクの設定
  
  IPAddress myIP = WiFi.softAPIP();  // WiFi.softAPIP()でWiFi起動

  // 各種情報を表示
  Serial.print("SSID: ");
  Serial.println(ssid);
  Serial.print("AP IP address: ");
  Serial.println(myIP);

  // GETリクエストに対するハンドラーを登録
  // rootにアクセスされた時のレスポンス
  server.on("/", HTTP_GET, [](AsyncWebServerRequest *request){
    request->send(SPIFFS, "/index.html");
  });
  // style.cssにアクセスされた時のレスポンス
  server.on("/style.css", HTTP_GET, [](AsyncWebServerRequest *request){
    request->send(SPIFFS, "/style.css", "text/css");
  });

  // LED の制御変数の変更リクエスト
  server.on(
    "/post_test",
    HTTP_POST,
    [](AsyncWebServerRequest * request){},
    NULL,
    [](AsyncWebServerRequest * request, uint8_t *data, size_t len, size_t index, size_t total) {
      String resjson = "";
 
      for (size_t i = 0; i < len; i++) {
        //Serial.write(data[i]);
        resjson.concat(char(data[i]));
      }
 
      Serial.println(resjson);
      DeserializationError error = deserializeJson(doc, resjson);

      if(error){
        Serial.println("deserializeJson() faild");
        request->send(400);
      }
      else{
        led_status = doc["LED_STATUS"];       //zz Tilt Motor Default SPEED
        request->send(200);
      }
  });

  led_status = 0;

  // サーバースタート
  server.begin();

  Serial.println("Server start!");


void loop() {
while (a < 100){
   while (!(a == 10))  
   {
    switch(led_status)
    {
    case 1:
      if(cou == 10)
      {     
        Serial.print("これ以上は入力できません\n");       
        break;
      }
      val[cou] = 1;
      cou++;
      led_status = 0;
      break;
    case 2:
      if (cou == 10)
      {
        Serial.print("これ以上は入力できません\n");
        break;
      }
      val[cou] = 2;
      cou++;
      led_status = 0;   
      break;
    case 3:
      if (cou == 10)
      {
        Serial.print("これ以上は入力できません\n");
        break;
      }
      val[cou] = 3;
      cou++;
      led_status = 0;    
      break;
    case 4:
      if (cou == 10)
      {
        Serial.print("これ以上は入力できません\n");
        break;
      }
      val[cou] = 4;
      cou++;
      led_status = 0;
      break;
    case 5:
      if (cou == 10)
      {
        Serial.print("これ以上は入力できません\n");
        break;
      }
      val[cou] = 5;
      cou++;
      led_status = 0;
      break;
    case 6:
      if (cou == 10)
      {
        Serial.print("これ以上は入力できません\n");
        break;
      }
      val[cou] = 6;
      cou++;
      led_status = 0;
      break;
    case 7:
      cou--;
      led_status = 0;
      break;
    case 8:
      a = 10;
      led_status = 0;
      break; 
    default:   
      delay(100);
      break;
    }
  }
 led_status = 0;
  for (b = 0;b < cou;b++)
  {
    if (led_status == 9){
      Serial.print("緊急停止\n");
      break;
    }
    switch(val[b])
    {
    case 1 :
      Serial.print("右\n");
      ledcWrite(0, 50);
      ledcWrite(1, 255);
      ledcWrite(2, 50);
      ledcWrite(3, 255);
      delay(5000);
      ledcWrite(0, 0);
      ledcWrite(1, 0);
      ledcWrite(2, 0);
      ledcWrite(3, 0);
      break;
    case 2:
      Serial.print("左\n");
      ledcWrite(0, 255);
      ledcWrite(1, 50);
      ledcWrite(2, 255);
      ledcWrite(3, 50);
      delay(5000);
      ledcWrite(0, 0);
      ledcWrite(1, 0);
      ledcWrite(2, 0);
      ledcWrite(3, 0);
      break;
    case 3:
      Serial.print("前\n");
      ledcWrite(0, 50);
      ledcWrite(1, 50);
      ledcWrite(2, 255);
      ledcWrite(3, 255);
      delay(5000);
      ledcWrite(0, 0);
      ledcWrite(1, 0);
      ledcWrite(2, 0);
      ledcWrite(3, 0);
      break;
    case 4:
      Serial.print("後\n");
      ledcWrite(0, 255);
      ledcWrite(1, 255);
      ledcWrite(2, 50);
      ledcWrite(3, 50);
      delay(5000);
      ledcWrite(0, 0);
      ledcWrite(1, 0);
      ledcWrite(2, 0);
      ledcWrite(3, 0);
      break;
    case 5:
      Serial.print("上\n");
      ledcWrite(0, 255);
      ledcWrite(1, 255);
      ledcWrite(2, 255);
      ledcWrite(3, 255);
      delay(5000);
      ledcWrite(0, 0);
      ledcWrite(1, 0);
      ledcWrite(2, 0);
      ledcWrite(3, 0);
      break;
    case 6:
      Serial.print("下\n");
      ledcWrite(0, 50);
      ledcWrite(1, 50);
      ledcWrite(2, 50);
      ledcWrite(3, 50);
      delay(5000);
      ledcWrite(0, 0);
      ledcWrite(1, 0);
      ledcWrite(2, 0);
      ledcWrite(3, 0);
      break;
    default:
      break;
    }
  }
 cou = 0;
 a = 0;
 val[0] = 0;
 val[1] = 0;
 val[2] = 0;
 val[3] = 0;
 val[4] = 0;
 val[5] = 0;
 val[6] = 0;
 val[7] = 0;
 val[8] = 0;
 val[9] = 0;
 b = 0;
}
 }
}
}
