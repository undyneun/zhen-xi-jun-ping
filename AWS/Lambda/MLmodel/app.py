import json
import boto3
import cv2
import numpy as np
import joblib
import matplotlib
import os
import base64
# 設定 matplotlib 後端為 Agg (非互動模式)，否則在 Lambda 會報錯
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from inference_sdk import InferenceHTTPClient

# 初始化 S3
s3 = boto3.client('s3')
# 請修改成你的 S3 Bucket 名稱
BUCKET_NAME = 'zhen-xi-jun-ping'
ROBOFLOW_API_KEY = "XtEelcAjJ3jKAL1RSakL" 
client = InferenceHTTPClient(
    api_url="https://serverless.roboflow.com",
    api_key=ROBOFLOW_API_KEY
)

# 載入模型 (在 Docker 裡，檔案就在當前目錄)
MODEL_PATH = "beetle_svm_model.joblib"
SCALER_PATH = "beetle_scaler.joblib"
CLASS_NAMES_PATH = "class_names.json"

print("Loading models...")
model = joblib.load(MODEL_PATH)
scaler = joblib.load(SCALER_PATH)
with open(CLASS_NAMES_PATH, 'r') as f:
    class_names = json.load(f)
print("Models loaded.")

def extract_features(image):
    # 顏色
    # img = cv2.resize(image, (480, 640))
    # mask = np.any(img != [0, 0, 0], axis=2).astype(np.uint8) * 255
    # hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    # h_hist = cv2.calcHist([hsv], [0], mask, [16], [0, 180])
    # s_hist = cv2.calcHist([hsv], [1], mask, [16], [0, 256])
    # h_hist = cv2.normalize(h_hist, h_hist)
    # s_hist = cv2.normalize(s_hist, s_hist)
    # color_features = np.concatenate([h_hist, s_hist]).flatten()
    # return color_features

    # 1. 轉為灰階
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    _, binary = cv2.threshold(gray, 1, 255, cv2.THRESH_BINARY)
    
    contours, _ = cv2.findContours(
        binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )

    if len(contours) == 0:
    # 回傳「安全的特徵」
        return np.zeros(7)
    
    cnt = max(contours, key=cv2.contourArea)
    
    area = cv2.contourArea(cnt)
    perimeter = cv2.arcLength(cnt, True)
    
    x, y, w, h = cv2.boundingRect(cnt)
    aspect_ratio = w / h
    
    circularity = 4 * np.pi * area / (perimeter ** 2 + 1e-6)
    
    hu = cv2.HuMoments(cv2.moments(cnt)).flatten()

    return hu


def run_occlusion_sensitivity(img, model, scaler, patch_size=32):
    """
    執行遮蔽敏感度分析
    """
    h, w, _ = img.shape
    heatmap = np.zeros((h, w))
    
    # 1. 取得原始特徵與預測
    orig_feat = extract_features(img)
    orig_feat_scaled = scaler.transform([orig_feat])
    orig_prob = model.predict_proba(orig_feat_scaled)[0]
    
    target_class_idx = np.argmax(orig_prob)
    target_conf = orig_prob[target_class_idx]

    
    # 2. 滑動視窗 (為了 Lambda 速度，將 stride 設大一點)
    stride = patch_size // 2 
    
    for y in range(0, h - patch_size + 1, stride):
        for x in range(0, w - patch_size + 1, stride):
            print(f"patch strided at ({x}, {y})")
            occluded_img = img.copy()
            occluded_img[y:y+patch_size, x:x+patch_size] = [0, 0, 0]
            
            # 特徵提取與推理
            feat = extract_features(occluded_img)
            feat_scaled = scaler.transform([feat])
            prob = model.predict_proba(feat_scaled)[0]
            
            # 計算該區域對目標類別的貢獻（信心值下降量）
            drop = max(0, target_conf - prob[target_class_idx])
            heatmap[y:y+patch_size, x:x+patch_size] += drop

    return heatmap, target_class_idx, target_conf

def lambda_handler(event, context):
    try:
        image_key = event.get('image_key')
        s3_save_path = event.get("s3_save_path")
        local_input = f"/tmp/input_{image_key.split('/')[-1]}"
        local_output = f"/tmp/output_{s3_save_path.split('/')[-1]}"
        if not image_key or not s3_save_path:
            return {'statusCode': 400, 'body': 'Missing parameters'}
        
        # 1. 下載圖片
        print(f"Downloading {image_key} from {BUCKET_NAME}...")
        s3.download_file(BUCKET_NAME, image_key, local_input)
        if not os.path.exists(local_input):
            raise Exception(f"下載失敗，找不到檔案: {local_input}")
        file_size = os.path.getsize(local_input)
        print(f"下載成功，檔案大小: {file_size} bytes")
        if file_size == 0:
            raise Exception("錯誤：下載到的檔案大小為 0，請檢查上傳端是否上傳了空檔案")
        
        # 2. 叫 Roboflow 篩出瓶子部分
        print("Calling Roboflow Workflow...")
        try:
            result = client.run_workflow(
                workspace_name="imagetoimagesearchclipfaiss",
                workflow_id="playground-seg-preview-pcs",
                images={
                    "image": local_input  # 傳入剛剛從 S3 下載的路徑
                },
                parameters={
                    "classes": "glass"
                },
                use_cache=False
            )
            
            # 檢查結果並取得 Base64
            if result and isinstance(result, list) and 'output' in result[0]:
                base64_string = result[0]['output']
                
                # --- Base64 轉 OpenCV 圖片的核心邏輯 ---
                img_data = base64.b64decode(base64_string)
                nparr = np.frombuffer(img_data, np.uint8)
                img_bgr = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                
                print("Roboflow 處理成功，已替換圖片為裁切後版本。")
            else:
                # 若 Roboflow 沒抓到東西，看你要報錯還是用原圖
                # 這裡示範：如果失敗則報錯
                raise Exception("Roboflow workflow did not return an output image.")

        except Exception as e:
            print(f"Roboflow 處理失敗: {e}")
            raise e  # 或者你可以選擇在這裡 fallback: img_bgr = cv2.imread(local_input)

        # 3. 讀取圖片
        if img_bgr is None:
            raise Exception("Failed to read image.")
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)
        
        # 4. 執行 Occlusion Sensitivity (XAI)
        # 注意：patch_size 越大越快，越小越精細。128x128 的圖建議用 32
        heatmap, target_idx, target_conf = run_occlusion_sensitivity(img_bgr, model, scaler, patch_size=32)
        print(f"{target_idx = }, {target_conf = }")

        # 5. 繪製結果圖
        # --- 繪圖邏輯：移除所有白邊 ---
        h, w, _ = img_rgb.shape
        dpi = 100  # 設定解析度
        
        # 5.1. 根據圖片原始像素比例建立 Figure
        fig = plt.figure(figsize=(w / dpi, h / dpi), dpi=dpi)
        
        # 5.2. 建立一個佔滿整個視窗的 Axes，範圍是 [左, 下, 寬, 高]，皆為 0~1
        ax = plt.Axes(fig, [0., 0., 1., 1.])
        ax.set_axis_off() # 關閉座標軸
        fig.add_axes(ax)
        
        # 5.3. 繪製圖片與熱力圖
        # img_rgb = cv2.cvtColor(cv2.imread(local_input), cv2.COLOR_BGR2RGB)
        ax.imshow(img_rgb)
        # 注意：heatmap 通常解析度較低，建議加上 interpolation='bilinear' 讓視覺更平滑
        ax.imshow(heatmap, cmap='jet', alpha=0.5, interpolation='bilinear')
        
        # 5.4. 儲存圖片，關鍵在於 pad_inches=0
        plt.savefig(local_output, pad_inches=0)
        plt.close(fig)
        
        # 6. 上傳到 S3
        print(f"Uploading result to {s3_save_path}...")
        s3.upload_file(local_output, BUCKET_NAME, s3_save_path, ExtraArgs={
            'ACL': 'public-read',
            'ContentType': 'image/jpeg'
        })
        
        return {
            'statusCode': 200,
            'body': json.dumps({"top_pred_class": int(target_idx)})
        }
        
    except Exception as e:
        raise e
