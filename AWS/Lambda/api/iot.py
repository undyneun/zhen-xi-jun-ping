import json
import boto3
import time
import os
from config import GET_CONNECT_DEVICE_TOPIC
from util import get_http_response

IOT_DATA_ENDPOINT = os.environ['IOT_DATA_ENDPOINT']
iot_service = boto3.client("iot-data", endpoint_url=f'https://{IOT_DATA_ENDPOINT}')
dynamodb_service = boto3.resource("dynamodb")
device_set = dynamodb_service.Table(os.environ['DB_TABLE_DEVICESET'])

# GET /iot/devices/{device_id}/connection
def handle_connect_device(payload):
    device_id = payload['device_id']

    # 重置狀態
    device_set.update_item(
        Key={"device_id": device_id},
        UpdateExpression="SET isConnected = :val",
        ExpressionAttributeValues={":val": False}
    )

    # 發送 ping
    iot_service.publish(
        topic=GET_CONNECT_DEVICE_TOPIC(device_id),
        qos=1,
        payload=json.dumps({
            "action": "ping"
        })
    )
    
    # 等待幾秒
    time.sleep(3)

    # 檢查裝置狀態
    device = device_set.get_item(Key={"device_id": device_id}).get("Item")
    print(f"{device = }")
    if device is None:
        return get_http_response(404, {"message": "Device not found"})
    if not device["isConnected"]:
        return get_http_response(400, {"message": "Device is not connected"})
    return get_http_response(200, {"message": "Device is connected"})

# POST /iot/devices/{device_id}/manual_trigger
def handle_manual_trigger(payload):
    device_id = payload['device_id']
    lambda_client = boto3.client('lambda')
    lambda_client.invoke(
        FunctionName='zhen-xi-jun-ping-autoDetect',
        # RequestResponse 為同步呼叫
        InvocationType='RequestResponse', 
        Payload=json.dumps({ 
            "test": "test",
            "device_id": device_id
        }),
    )
    return get_http_response(200, {"message": "Triggered"})
