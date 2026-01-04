import json
from requests_toolbelt.multipart import decoder
import base64
import email
from decimal import Decimal

def get_http_response(statusCode, body):
    return {
        "statusCode": statusCode,
        "body": json.dumps(body)
    }

def decimal2int(result):
    for key, value in result.items():
        if isinstance(value, Decimal):
            result[key] = int(value)
        if isinstance(value, dict):
            result[key] = decimal2int(value)
    return result

# def get_payload(event):
#     body = event.get("body")
#     body = json.loads(body) if body else {}
#     path_params = event.get("pathParameters")
#     if path_params == None:
#         path_params = {}
#     payload = {**body, **path_params}
#     return payload

def get_payload(event):
    # 1. 統一處理 Headers (轉小寫以防萬一) 與 Path Parameters
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    content_type = headers.get("content-type", "application/json")
    
    path_params = event.get("pathParameters") or {}
    query_params = event.get('queryStringParameters') or {}
    # 預設 payload 包含 path parameters 與 query_params
    payload = {**path_params, **query_params}

    raw_body = event.get("body")
    if not raw_body:
        return payload

    # 2. 分流邏輯
    # === 情況 A: 處理 JSON (你原本的邏輯) ===
    if "application/json" in content_type:
        try:
            # 如果 API Gateway 把 JSON 也 Base64 編碼了，需要先解開
            if event.get("isBase64Encoded", False):
                decoded_body = base64.b64decode(raw_body).decode("utf-8")
                body_data = json.loads(decoded_body)
            else:
                body_data = json.loads(raw_body)
            
            # 合併進 payload
            payload.update(body_data)
        except Exception as e:
            print(f"JSON 解析失敗: {e}")

    # === 情況 B: 處理 Multipart (圖片上傳) ===
    elif "multipart/form-data" in content_type:
        try:
            # 準備二進位資料
            if event.get("isBase64Encoded", False):
                body_bytes = base64.b64decode(raw_body)
            else:
                # 這裡假設如果沒編碼就是 UTF-8 字串，轉成 bytes 供 email lib 解析
                body_bytes = raw_body.encode("utf-8")

            # 使用 email library 解析 multipart
            # 構造包含 Content-Type 的假 HTTP 訊息讓套件解析 Boundary
            msg_data = b'Content-Type: ' + content_type.encode() + b'\r\n\r\n' + body_bytes
            msg = email.message_from_bytes(msg_data)

            for part in msg.walk():
                if part.get_content_maintype() == 'multipart':
                    continue
                
                # 取得表單欄位名稱 (name="xxx")
                name = part.get_param('name', header='content-disposition')
                if not name:
                    continue

                # 取得內容
                data = part.get_payload(decode=True)

                if name == 'image': # 假設前端傳圖片的欄位名稱叫 "image"
                    # 圖片保留二進位 (bytes)，方便後續存到 S3
                    payload[name] = data
                else:
                    # 其他欄位嘗試轉回字串
                    payload[name] = data.decode('utf-8')
        except Exception as e:
            print(f"Multipart 解析失敗: {e}")

    return payload