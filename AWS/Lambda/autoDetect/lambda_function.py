import json
import boto3
import time
import os
from util import get_http_response

GET_EDGE_PHOTO_FILENAME = lambda id, curSec: f"edge_{id}_{curSec}.jpg"
S3_BUCKET_NAME = os.environ['S3_BUCKET_NAME']
IOT_DATA_ENDPOINT = os.environ['IOT_DATA_ENDPOINT']

s3_service = boto3.client('s3')
iot_service = boto3.client("iot-data", endpoint_url=f'https://{IOT_DATA_ENDPOINT}')
dynamodb_service = boto3.resource("dynamodb")
device_set = dynamodb_service.Table(os.environ['DB_TABLE_DEVICESET'])

def trigger_device(device, current_time):
    device_id = device["device_id"]
    print(f"Triggering {device_id}...")

    # 生成 S3 網址
    presigned_url = s3_service.generate_presigned_url(
        'put_object',
        Params={
            'Bucket': S3_BUCKET_NAME, 
            'Key': GET_EDGE_PHOTO_FILENAME(device_id, current_time), 
            'ContentType': 'image/jpeg'
        },
        ExpiresIn=300 # 5 分鐘
    )

    # 發送 MQTT 到該裝置專屬的 Topic
    iot_service.publish(
        topic=f"device/{device_id}/command/collect",
        qos=1,
        payload=json.dumps({
            "action": "capture",
            "upload_url": presigned_url,
            "current_time": str(current_time),
        })
    )
    

def main(isTest, device_id):
    if device_id == None:
        current_time = int(time.time())
        triggered_devices = []
        devices = device_set.scan()["Items"]
        for device in devices:
            device_id = device["device_id"]
            if (
                isTest or (
                    not device["isError"] and
                    (current_time - int(device.get("lastDetectSecond", 0))) > int(device["detectFreq"])*60
                )
            ):
                trigger_device(device, current_time)
                triggered_devices.append(device_id)
        return triggered_devices
    else:
        device = device_set.get_item(Key={"device_id": device_id})
        if "Item" not in device:
            return get_http_response(404, {"message": "Device not found"})
        
        trigger_device(device["Item"], int(time.time()))
        return [device_id]

def lambda_handler(event, context):
    triggered_devices = main(event['test'], event.get("device_id", None))
    return get_http_response(200, {"triggered_devices": triggered_devices})
        