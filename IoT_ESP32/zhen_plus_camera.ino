#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include "secrets.h"
#include "camera_app.h"
#include "aws_app.h" 

#define MQTT_BUF_SIZE 2048 
String subCollectTopic = String("device/") + DEVICE_ID + "/command/collect";
String subConnectTopic = String("device/") + DEVICE_ID + "/command/connect";

WiFiClientSecure net;
PubSubClient client(net);

// --- MQTT Callback ---
// 因為 callback 格式固定，我們在這裡接住，然後丟給 AWSApp 處理
void callback(char* topic, byte* payload, unsigned int length) {
  handleAWSMessage(payload, length, client);
  // 給系統一點時間回收記憶體和 Socket
  delay(100);
}

// --- AWS 連線函式 ---
void connectAWS() {
  if(WiFi.status() != WL_CONNECTED) return;

  net.setCACert(AWS_CERT_CA);
  net.setCertificate(AWS_CERT_CRT);
  net.setPrivateKey(AWS_CERT_PRIVATE);

  client.setServer(AWS_IOT_ENDPOINT, 8883);
  client.setCallback(callback);
  client.setBufferSize(MQTT_BUF_SIZE); 

  Serial.println("Connecting to AWS...");
  String clientId = String("ESP32_CAM_") + DEVICE_ID;
  
  if (client.connect(clientId.c_str())) {
    Serial.println("AWS Connected!");
    client.subscribe(subCollectTopic.c_str());
    Serial.print("Subscribed to: ");
    Serial.println(subCollectTopic);
    client.subscribe(subConnectTopic.c_str());
    Serial.print("Subscribed to: ");
    Serial.println(subConnectTopic);
  } else {
    Serial.print("Failed, rc="); 
    Serial.println(client.state());
  }
}

void setup() {
  Serial.begin(115200);
  Serial.setDebugOutput(true);

  // 1. 初始化相機
  initCamera();

  // 2. 連接 WiFi
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("WiFi Connecting");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500); Serial.print(".");
  }
  Serial.println("\nWiFi Connected");
  Serial.println(WiFi.localIP());

  // 3. 啟動 Web Server
  startCameraServer();

  // 4. 連接 AWS
  connectAWS();
}

void loop() {
  if (!client.connected()) {
    connectAWS();
  }
  client.loop();
}
