#ifndef AWS_APP_H
#define AWS_APP_H

#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include "secrets.h"
#include "esp_camera.h"

#define INPUT_BUFFER_SIZE 1024
#define OUTPUT_BUFFER_SIZE 200
#define SUCCESS_STATUS "success"
#define FAILED_STATUS "failed"

String pubCollectTopic = String("device/") + DEVICE_ID + "/report/collect";
String pubConnectTopic = String("device/") + DEVICE_ID + "/report/connect";

bool uploadToS3(const char* full_url, uint8_t* image_data, size_t image_len) {
  if (WiFi.status() != WL_CONNECTED) return false;
  WiFi.setSleep(false); // 依然建議關閉省電

  // 1. 解析 URL (提取 Host 和 Path)
  String urlStr = String(full_url);
  int httpsIndex = urlStr.indexOf("https://");
  if (httpsIndex < 0) { Serial.println("Not HTTPS"); return false; }
  
  int pathStart = urlStr.indexOf('/', httpsIndex + 8);
  String host = urlStr.substring(httpsIndex + 8, pathStart);
  String path = urlStr.substring(pathStart);

  // 2. 建立連線
  WiFiClientSecure client;
  client.setInsecure();
  client.setTimeout(15000); // 15秒連線超時

  Serial.printf("Connecting to %s...\n", host.c_str());
  if (!client.connect(host.c_str(), 443)) {
    Serial.println("Connection failed!");
    return false;
  }

  // 3. 手動發送 HTTP Header
  Serial.println("Sending Headers...");
  client.print("PUT " + path + " HTTP/1.1\r\n");
  client.print("Host: " + host + "\r\n");
  client.print("Content-Type: image/jpeg\r\n");
  client.print("Content-Length: " + String(image_len) + "\r\n");
  client.print("Connection: close\r\n\r\n"); // 結束 Header

  // 4. ★ 關鍵：分塊發送圖片數據 (每塊 1KB)
  // 這樣做可以避免塞爆 SSL Buffer，也不會觸發 Watchdog
  size_t chunkSize = 1024; 
  size_t sent = 0;
  
  Serial.println("Sending Body...");
  while (sent < image_len) {
    size_t toSend = (image_len - sent) > chunkSize ? chunkSize : (image_len - sent);
    
    // 發送這一塊
    size_t written = client.write(image_data + sent, toSend);
    
    if (written == 0) {
       Serial.println("Write failed/Interrupted!");
       client.stop();
       return false;
    }
    sent += written;
    
    // 餵一下 Watchdog，防止重啟
    yield(); 
  }

  // 5. 讀取伺服器回應
  Serial.println("Waiting for response...");
  while (client.connected() && !client.available()) {
    delay(10); // 等待回應
  }

  // 簡單檢查回應是否包含 "200 OK"
  bool success = false;
  while (client.available()) {
    String line = client.readStringUntil('\n');
    if (line.indexOf("200 OK") >= 0) {
      success = true;
    }
  }

  client.stop();
  
  if (success) Serial.println("S3 Upload Success!");
  else Serial.println("S3 Upload Failed (No 200 OK)");
  
  return success;
}

void capture(
  const StaticJsonDocument<INPUT_BUFFER_SIZE>& doc,
  PubSubClient& mqttClient
) {
  Serial.println("Taking Picture...");

  StaticJsonDocument<OUTPUT_BUFFER_SIZE> response;
  const char* uploadUrl = doc["upload_url"];
  const char* currentTime = doc["current_time"];
  response["action"] = "capture";
  response["time"] = (currentTime != NULL) ? currentTime : "unknown";

  camera_fb_t * fb = esp_camera_fb_get();
  // 抓不了 camera
  if (!fb) {
    response["status"] = FAILED_STATUS;
    response["message"] = "Camera busy/failed";
    Serial.println("Camera busy/failed");
  // 能抓 camera
  } else {
    Serial.println("Uploading to S3...");
    if(uploadToS3(uploadUrl, fb->buf, fb->len)){
      response["status"] = SUCCESS_STATUS;
      response["message"] = "";
      Serial.println("Upload Success!");
    } else {
      response["status"] = FAILED_STATUS;
      response["message"] = "Upload S3 Failed!";
      Serial.println("Upload S3 Failed!");
    }
    esp_camera_fb_return(fb); 
  }

  char buffer[OUTPUT_BUFFER_SIZE];
  serializeJson(response, buffer);

  if (!mqttClient.connected()) {
    Serial.println("MQTT disconnected before publish!");
  }

  bool ok = mqttClient.publish(pubCollectTopic.c_str(), buffer);
  Serial.println(ok ? "MQTT Publish OK" : "MQTT Publish FAILED");
}

void ping(PubSubClient& mqttClient) {
  Serial.println("Ping");
  StaticJsonDocument<OUTPUT_BUFFER_SIZE> response;
  response["status"] = SUCCESS_STATUS;
  response["action"] = "ping";

  char buffer[OUTPUT_BUFFER_SIZE];
  serializeJson(response, buffer);
  mqttClient.publish(pubConnectTopic.c_str(), buffer);
}

// --- MQTT Callback 處理 ---
// 注意：我們需要將 client 和 topic 傳進來，或者在這裡處理邏輯
void handleAWSMessage(
  byte* payload, 
  unsigned int length, 
  PubSubClient& mqttClient
) {
  StaticJsonDocument<INPUT_BUFFER_SIZE> doc;
  deserializeJson(doc, payload);
  const char* action = doc["action"];

  if (strcmp(action, "capture") == 0) {
    capture(doc, mqttClient);
  } else if (strcmp(action, "ping") == 0) {
    ping(mqttClient);
  }
}

#endif