# zhen-xi-jun-ping

![Project Cover](Docs/demo_cover.png)

## 📖 專案簡介 (Introduction)
這是一個結合 **AI** 與 **IoT (ESP32)** 的智慧系統，旨在解決**不能隨時照顧到放在遠處中的菌瓶**。透過手機App，使用者可以即時監控現場狀況，定時偵測後當菌瓶出現異常時能立刻通知使用者。

### 🚀 核心功能
- **AI 辨識**：AWS 平台執行 AI 影像辨識模型，偵測菌瓶外觀的狀態。
- **IoT 控制**：ESP32 回傳上傳圖片觸發AI辨識。
- **App 監控**：透過 MQTT 與 AWS 傳輸數據，在 App 上視覺化呈現。

## 🛠️ 系統架構 (System Architecture)
![Architecture1](Docs/architecture1.png)
![Architecture4](Docs/architecture4.png)
![Architecture2](Docs/architecture2.png)
![Architecture3](Docs/architecture3.png)

### 技術堆疊 (Tech Stack)
- **IoT Node**: ESP32
- **Connectivity**: MQTT Protocol / AWS IoT Core
- **Dashboard**: Typescript based App

## 🔌 硬體配置 (Hardware Setup)
![Wiring](Docs/wiring_diagram.jpg)

## 💻 安裝與執行 (Installation)
### 1. 啟動 App
```bash
cd App
npm install
npx expo start
```
接著用手機掃描出現的QR Code開始使用

### 2. ESP32 設定
* 使用 Arduino IDE 開啟 IoT_ESP32/secrets.h
* 修改 WiFi SSID 與 Password
* 上傳至開發板

## 🎥 成果展示
https://www.youtube.com/watch?v=AdI_2tVIdcc

## 👨‍💻 開發團隊
* B11223209 許銘順 - 負責文件
* B11223223 彭凱汶 - 負責 AWS 服務
* B11223225 柳東育 - 負責提供 AI 訓練資料
* 隱藏隊員 B11223229 周炫璋 - 負責 App
