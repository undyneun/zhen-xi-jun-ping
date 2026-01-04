#ifndef CAMERA_APP_H
#define CAMERA_APP_H

#include "esp_camera.h"
#include "esp_http_server.h"
#include "board_config.h"

// ==========================================
// 串流設定
// ==========================================
#define PART_BOUNDARY "123456789000000000000987654321"
static const char* _STREAM_CONTENT_TYPE = "multipart/x-mixed-replace;boundary=" PART_BOUNDARY;
static const char* _STREAM_BOUNDARY = "\r\n--" PART_BOUNDARY "\r\n";
static const char* _STREAM_PART = "Content-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n";

// 設定直播用的解析度
#define UPDATE_SCREEN_INTERVAL 100

httpd_handle_t stream_httpd = NULL;

// ==========================================
// 1. 新增：單張照片擷取函數 (給下載用)
// ==========================================
static esp_err_t capture_handler(httpd_req_t *req) {
    camera_fb_t *fb = NULL;
    esp_err_t res = ESP_OK;

    // 獲取一幀畫面
    fb = esp_camera_fb_get();
    if (!fb) {
        Serial.println("Camera capture failed");
        httpd_resp_send_500(req);
        return ESP_FAIL;
    }

    // 設定 Header 為 JPEG
    httpd_resp_set_type(req, "image/jpeg");
    httpd_resp_set_hdr(req, "Content-Disposition", "inline; filename=capture.jpg");
    httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");

    // 發送圖片數據
    res = httpd_resp_send(req, (const char *)fb->buf, fb->len);

    // 釋放記憶體
    esp_camera_fb_return(fb);
    return res;
}

// ==========================================
// 2. 原有的：串流處理函數
// ==========================================
static esp_err_t stream_handler(httpd_req_t *req) {
  camera_fb_t *fb = NULL;
  esp_err_t res = ESP_OK;
  size_t _jpg_buf_len = 0;
  uint8_t *_jpg_buf = NULL;
  char *part_buf[64];

  res = httpd_resp_set_type(req, _STREAM_CONTENT_TYPE);
  if (res != ESP_OK) return res;

  while (true) {
    fb = esp_camera_fb_get();
    if (!fb) {
      res = ESP_FAIL;
    } else {
      _jpg_buf_len = fb->len;
      _jpg_buf = fb->buf;
    }

    if (res == ESP_OK) {
      size_t hlen = snprintf((char *)part_buf, 64, _STREAM_PART, _jpg_buf_len);
      res = httpd_resp_send_chunk(req, (const char *)part_buf, hlen);
    }
    if (res == ESP_OK) {
      res = httpd_resp_send_chunk(req, (const char *)_jpg_buf, _jpg_buf_len);
    }
    if (res == ESP_OK) {
      res = httpd_resp_send_chunk(req, _STREAM_BOUNDARY, strlen(_STREAM_BOUNDARY));
    }

    if (fb) {
      esp_camera_fb_return(fb);
      fb = NULL;
      _jpg_buf = NULL;
    }

    if (res != ESP_OK) break;
    vTaskDelay(1); 
    // vTaskDelay(pdMS_TO_TICKS(UPDATE_SCREEN_INTERVAL)); 
  }
  return res;
}

// ==========================================
// 3. 修改：網頁介面 (HTML + JS)
// ==========================================
// 使用 Raw String Literal (R"====(...)====") 來方便塞 HTML 代碼
static const char PROGMEM INDEX_HTML[] = R"=====(
<!doctype html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>ESP32-CAM Recorder</title>
    <style>
        body { font-family: Arial, sans-serif; text-align: center; background: #222; color: #fff; margin:0; padding:20px; }
        img { max-width: 100%; border: 3px solid #555; border-radius: 8px; }
        .controls { margin-top: 20px; }
        button { 
            padding: 15px 30px; font-size: 18px; border: none; border-radius: 5px; cursor: pointer; color: white; margin: 5px;
        }
        .btn-start { background-color: #28a745; }
        .btn-stop { background-color: #dc3545; display: none; }
        #status { margin-top: 10px; color: #aaa; font-size: 14px; }
    </style>
</head>
<body>
    <h2>ESP32 Data Collector</h2>
    <img src="/stream" id="stream">
    
    <div class="controls">
        <button id="startBtn" class="btn-start" onclick="toggleRecording(true)">開始錄製 (Save to PC)</button>
        <button id="stopBtn" class="btn-stop" onclick="toggleRecording(false)">停止錄製</button>
    </div>
    <div id="status">等待操作...</div>

    <script>
        let isRecording = false;
        let count = 0;
        
        // 這裡設定下載間隔 (毫秒)，太快瀏覽器會當機，建議 200ms - 500ms
        const INTERVAL_MS = 500; 

        function toggleRecording(state) {
            isRecording = state;
            const startBtn = document.getElementById('startBtn');
            const stopBtn = document.getElementById('stopBtn');
            const statusDiv = document.getElementById('status');

            if (isRecording) {
                startBtn.style.display = 'none';
                stopBtn.style.display = 'inline-block';
                statusDiv.innerText = "正在錄製中... 請允許瀏覽器下載多個檔案";
                statusDiv.style.color = "#0f0";
                captureLoop();
            } else {
                startBtn.style.display = 'inline-block';
                stopBtn.style.display = 'none';
                statusDiv.innerText = "錄製已停止。共儲存 " + count + " 張";
                statusDiv.style.color = "#aaa";
                count = 0;
            }
        }

        async function captureLoop() {
            if (!isRecording) return;

            try {
                // 1. 請求單張圖片
                // 加入時間戳參數避免瀏覽器快取 (?t=...)
                const response = await fetch('/capture?t=' + new Date().getTime());
                const blob = await response.blob();

                // 2. 產生檔名 (YYYYMMDD_HHMMSS_MS.jpg)
                const now = new Date();
                const filename = `img_${now.getFullYear()}${String(now.getMonth()+1).padStart(2,'0')}${String(now.getDate()).padStart(2,'0')}_` +
                                 `${String(now.getHours()).padStart(2,'0')}${String(now.getMinutes()).padStart(2,'0')}${String(now.getSeconds()).padStart(2,'0')}_` +
                                 `${String(now.getMilliseconds()).padStart(3,'0')}.jpg`;

                // 3. 觸發下載
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.style.display = 'none';
                a.href = url;
                a.download = filename;
                document.body.appendChild(a);
                a.click();
                
                // 清理
                window.URL.revokeObjectURL(url);
                document.body.removeChild(a);

                count++;
                document.getElementById('status').innerText = "已儲存: " + count + " 張";

            } catch (err) {
                console.error("Capture failed:", err);
            }

            // 繼續下一張 (如果有開啟錄製)
            if (isRecording) {
                setTimeout(captureLoop, INTERVAL_MS);
            }
        }
    </script>
</body>
</html>
)=====";

static esp_err_t index_handler(httpd_req_t *req) {
    httpd_resp_set_type(req, "text/html");
    return httpd_resp_send(req, INDEX_HTML, HTTPD_RESP_USE_STRLEN);
}

// ==========================================
// 初始化相機
// ==========================================
void initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer = LEDC_TIMER_0;
  config.pin_d0 = Y2_GPIO_NUM;
  config.pin_d1 = Y3_GPIO_NUM;
  config.pin_d2 = Y4_GPIO_NUM;
  config.pin_d3 = Y5_GPIO_NUM;
  config.pin_d4 = Y6_GPIO_NUM;
  config.pin_d5 = Y7_GPIO_NUM;
  config.pin_d6 = Y8_GPIO_NUM;
  config.pin_d7 = Y9_GPIO_NUM;
  config.pin_xclk = XCLK_GPIO_NUM;
  config.pin_pclk = PCLK_GPIO_NUM;
  config.pin_vsync = VSYNC_GPIO_NUM;
  config.pin_href = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn = PWDN_GPIO_NUM;
  config.pin_reset = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.frame_size = FRAMESIZE_VGA; 
  config.pixel_format = PIXFORMAT_JPEG; 
  config.grab_mode = CAMERA_GRAB_WHEN_EMPTY;
  config.fb_location = CAMERA_FB_IN_PSRAM;
  config.jpeg_quality = 20; 
  config.fb_count = 2;

  if (esp_camera_init(&config) != ESP_OK) {
    Serial.println("Camera Init Failed");
    return;
  }

  sensor_t * s = esp_camera_sensor_get();
  if (s) {
    s->set_saturation(s, 2);     
    s->set_contrast(s, 1);       
    s->set_brightness(s, 0);     
    s->set_special_effect(s, 0); 
    s->set_whitebal(s, 1);       
  }
}

// ==========================================
// 啟動 Web Server (註冊路由)
// ==========================================
void startCameraServer() {
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.server_port = 80;

  // 1. 直播路由
  httpd_uri_t stream_uri = {
    .uri       = "/stream",
    .method    = HTTP_GET,
    .handler   = stream_handler,
    .user_ctx  = NULL
  };
  
  // 2. 單張擷取路由 (供 JS 下載用)
  httpd_uri_t capture_uri = {
    .uri       = "/capture",
    .method    = HTTP_GET,
    .handler   = capture_handler, // 對應上面的 capture_handler
    .user_ctx  = NULL
  };

  // 3. 首頁路由
  httpd_uri_t index_uri = {
    .uri       = "/",
    .method    = HTTP_GET,
    .handler   = index_handler, // 對應上面的 index_handler
    .user_ctx  = NULL
  };

  if (httpd_start(&stream_httpd, &config) == ESP_OK) {
    httpd_register_uri_handler(stream_httpd, &index_uri);
    httpd_register_uri_handler(stream_httpd, &stream_uri);
    httpd_register_uri_handler(stream_httpd, &capture_uri); // 記得註冊這個
    Serial.println("Camera Server Ready");
  }
}

#endif