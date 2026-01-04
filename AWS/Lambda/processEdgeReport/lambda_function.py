import json
import boto3
import os
import uuid
import datetime
from config import GET_EDGE_PHOTO_FILENAME, GET_AI_PHOTO_FILENAME, GET_S3_PHOTO_URL, SUCCESS_STATUS
from db_item_default import DETECT_RECORD_DEFAULT_ITEM

lambda_service = boto3.client('lambda')
dynamodb_service = boto3.resource("dynamodb")
device_set = dynamodb_service.Table(os.environ['DB_TABLE_DEVICESET'])
detect_record = dynamodb_service.Table(os.environ['DB_TABLE_DETECTRECORD'])

def success_capture(event):
    print("success_capture()")
    # 偵測圖片
    response = lambda_service.invoke(
        FunctionName='zhen-xi-jun-ping-MLmodel',
        InvocationType='RequestResponse', 
        Payload=json.dumps({
            'image_key': GET_EDGE_PHOTO_FILENAME(event['device_id'], event['time']),
            "s3_save_path": GET_AI_PHOTO_FILENAME(event['time'])
        }),
    )
    result = json.loads(response['Payload'].read().decode('utf-8'))
    print(f"result: {result}")
    # 如果 result 是字串，我們再解析一次
    if isinstance(result, str):
        result = json.loads(result)
    # 如果 ML Lambda 回傳的是標準的 Lambda Proxy 格式，body 可能也是字串
    if 'body' in result and isinstance(result['body'], str):
        result['body'] = json.loads(result['body'])
    if 'FunctionError' in response:
        print(f"❌ 被呼叫的 Lambda 發生錯誤: {response['FunctionError']}")
        raise Exception("ML Model Lambda Failed")
    image_url = GET_S3_PHOTO_URL(GET_AI_PHOTO_FILENAME(event['time']))

    # TODO: 偵測環境因素

    # 回存偵測紀錄
    item = DETECT_RECORD_DEFAULT_ITEM.copy()
    item["detect_record_id"] = str(uuid.uuid4())
    item["bottleStateID"] = 0 if result["body"]["top_pred_class"]==1 else 2
    # item["EnvStateID"] =
    item["device_id"] = event['device_id']
    item["orgPhotoUrl"] = GET_S3_PHOTO_URL(GET_EDGE_PHOTO_FILENAME(event['device_id'], event['time']))
    item["aiPhotoUrl"] = GET_S3_PHOTO_URL(GET_AI_PHOTO_FILENAME(event['time']))
    # item["temperature"] = 
    # item["humidity"] =
    item["detectTime"] = int(event['time'])
    detect_record.put_item(Item=item)


def failed_capture(event):
    print("failed_capture()")

    # 裝置設定錯誤
    device_set.update_item(
        Key={"device_id": event['device_id']},
        UpdateExpression="SET isError = :val",
        ExpressionAttributeValues={":val": True}
    )

    # 儲存錯誤偵測紀錄
    item = DETECT_RECORD_DEFAULT_ITEM.copy()
    item["detect_record_id"] = str(uuid.uuid4())
    item["device_id"] = event['device_id']
    item["detectTime"] = int(event['time'])
    item["isError"] = True
    detect_record.put_item(Item=item)


def ping(event):
    print("ping()")

    # 更新裝置狀態
    device_set.update_item(
        Key={"device_id": event['device_id']},
        UpdateExpression="SET isConnected = :val",
        ExpressionAttributeValues={":val": True}
    )

def capture(event):
    #TODO: 確保圖片和環境數據 valid
    print("capture()")

    # 更新資料庫的 lastDetectSecond 時間
    device_set.update_item(
        Key={'device_id': event['device_id']},
        UpdateExpression="set lastDetectSecond = :t",
        ExpressionAttributeValues={':t': int(event['time'])}
    )
    if event["status"] == SUCCESS_STATUS:
        success_capture(event)
    else:
        failed_capture(event)

action_to_handler = {
    "capture": capture,
    "ping": ping,
}

def lambda_handler(event, context):
    print("Received event:", json.dumps(event))
    action = event['action']
    func = action_to_handler[action]
    func(event)