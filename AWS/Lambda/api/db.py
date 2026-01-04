import json
import boto3
import botocore.exceptions
import os
import uuid
import time

from util import get_http_response, decimal2int
from db_item_default import DEVICE_SET_DEFAULT_ITEM, DETECT_RECORD_DEFAULT_ITEM
from run_MLmodel import run_AI_model_detect
from config import GET_AI_PHOTO_FILENAME, GET_S3_PHOTO_URL

BUCKET_NAME = os.environ['S3_BUCKET_NAME']


s3_service = boto3.client('s3')
dynamodb_service = boto3.resource("dynamodb")
device_set = dynamodb_service.Table(os.environ['DB_TABLE_DEVICESET'])
detect_record = dynamodb_service.Table(os.environ['DB_TABLE_DETECTRECORD'])
detect_record_state = dynamodb_service.Table(os.environ['DB_TABLE_DETECTRECORDSTATE'])

# POST /db/devices
def handle_create_device(payload):
    item = DEVICE_SET_DEFAULT_ITEM.copy()
    item["device_id"] = payload["device_id"]
    item["name"] = payload["name"]

    try:
        device_set.put_item(
            Item=item,
            ConditionExpression="attribute_not_exists(device_id)",
        )
    except botocore.exceptions.ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            # 在這裡客製化你的錯誤訊息
            return get_http_response(409, {"message": "The device id already exists"})
        else:
            raise e

    return get_http_response(200, item)

# GET /db/devices/{device_id}
def handle_get_a_device(payload):
    key = payload["device_id"]
    item = device_set.get_item(Key={"device_id": key}).get("Item")
    if not item:
        return get_http_response(404, {"message": "Item not found"})

    item = decimal2int(item)
    return get_http_response(200, item)
    
# PUT /db/devices/{devices_id}
def handle_update_a_device(payload):
    key = payload["device_id"]
    item = device_set.get_item(Key={"device_id": key}).get("Item")
    if not item:
        return get_http_response(404, {"message": "Item not found"})

    item = decimal2int(item)
    for k, v in payload.items():
        if k not in item: continue
        item[k] = v
    cur_time = int(time.time())
    item["lastEditTime"] = cur_time
    device_set.put_item(Item=item)
    return get_http_response(200, item)
    
# POST /db/devices/query
def handle_query_devices(payload):
    # 1. 取得請求中的所有 IDs 並去重（避免重複 ID 導致數量對不上的誤判）
    device_ids = list(set(payload.get("device_ids", [])))
    
    if not device_ids:
        return get_http_response(400, {"message": "device_ids list cannot be empty"})

    client = boto3.client("dynamodb")
    request_items = {
        device_set.name: {"Keys": [{"device_id": {"S": id_}} for id_ in device_ids]}
    }
    
    # 2. 執行 BatchGetItem
    response = client.batch_get_item(RequestItems=request_items)
    retrieved_items = response["Responses"].get(device_set.name, [])

    # 3. 比對數量：如果回傳數量小於請求數量，代表有 ID 不存在
    if len(retrieved_items) < len(device_ids):
        # 進階：找出具體是哪個 ID 找不到
        found_ids = {item["device_id"]["S"] for item in retrieved_items}
        missing_ids = list(set(device_ids) - found_ids)
        
        return get_http_response(404, {
            "message": "Some devices were not found",
            "missing_device_ids": missing_ids
        })

    # 4. 格式化回傳結果 (保持您原有的邏輯)
    devices = [{k: v[list(v.keys())[0]] for k, v in item.items()} for item in retrieved_items]

    return get_http_response(200, {"devices": devices})

# POST /db/manual_detect_records
def handle_create_manual_detect_record(payload):
    temperature = int(payload["temperature"])
    humidity = int(payload["humidity"])

    item = {
        "bottleStateID": 0, 
        "envStateID": 3, 
        "aiPhotoUrl": "",
    }
    UUID = str(uuid.uuid4())
    s3_image_path = f"Manual_input_{UUID}.jpg"
    local_image_path = f"/tmp/{UUID}.jpg"

    # 存圖片到本地
    with open(local_image_path, "wb") as f:
        f.write(payload["image"])

    # 存圖片到 S3
    s3_service.upload_file(local_image_path, BUCKET_NAME, s3_image_path, ExtraArgs={
        'ACL': 'public-read',           # 設定為公開讀取
        'ContentType': 'image/jpeg'     # ★ 強烈建議加上這個，否則瀏覽器打開連結會變下載而不是預覽
    })

    # AI 偵測圖片
    response = run_AI_model_detect(s3_image_path, GET_AI_PHOTO_FILENAME(UUID))
    print("run_AI_model_detect response: ", response)
    item["aiPhotoUrl"] = GET_S3_PHOTO_URL(GET_AI_PHOTO_FILENAME(UUID))

    # 如果 response 是字串，我們再解析一次
    if isinstance(response, str):
        response = json.loads(response)
    # 如果 ML Lambda 回傳的是標準的 Lambda Proxy 格式，body 可能也是字串
    if 'body' in response and isinstance(response['body'], str):
        response['body'] = json.loads(response['body'])

    # 瓶子狀態ID跟模型輸出一致
    item["bottleStateID"] = 0 if response["body"]["top_pred_class"]==1 else 2

    # if-else 偵測濕度溫度
    if (not 20 <= temperature <= 25) or (not 50 <= humidity <= 70):
        item["envStateID"] = 4

    return get_http_response(200, item)

# GET /db/devices/{device_id}/detect_records/ queryParams: /?s=####&e=#####
def handle_get_detect_records(payload):
    device_id = payload["device_id"]
    start_time = int(payload.get("s", 0))
    end_time = int(payload.get("e", time.time()))

    print(f"{device_id = }, {start_time = }, {end_time = }")

    response = detect_record.query(
        IndexName='device_id-detectTime-index', # 必須指定 Index 名稱
        KeyConditionExpression="device_id = :device_id AND detectTime BETWEEN :start_time AND :end_time",
        ExpressionAttributeValues={
            ":device_id": device_id,
            ":start_time": start_time,
            ":end_time": end_time,
        }
    )

    items = response.get("Items", [])
    items = [decimal2int(item) for item in items]

    return get_http_response(200, {"detect_records": items})

# GET /db/device_record_states
def handle_get_detect_record_states(payload):
    response = detect_record_state.scan()
    items = response.get("Items", [])
    items = [decimal2int(item) for item in items]
    return get_http_response(200, {"detect_record_states": items})
