import json
from requests_toolbelt.multipart import decoder
import base64
import email

from util import get_http_response, get_payload
from iot import handle_connect_device, handle_manual_trigger
from db import (
    handle_create_device, 
    handle_get_a_device, 
    handle_update_a_device, 
    handle_query_devices, 
    handle_create_manual_detect_record, 
    handle_get_detect_records,
    handle_get_detect_record_states,
)

KEY_TO_HANDLER = {
    ("POST", "/db/devices"): handle_create_device,
    ("GET", "/db/devices/{device_id}"): handle_get_a_device,
    ("PUT", "/db/devices/{device_id}"): handle_update_a_device,
    ("POST", "/db/devices/query"): handle_query_devices,
    ("POST", "/db/manual_detect_records"): handle_create_manual_detect_record,
    ("GET", "/iot/devices/{device_id}/connection"): handle_connect_device,
    ("GET", "/db/devices/{device_id}/detect_records"): handle_get_detect_records,
    ("GET", "/db/device_record_states"): handle_get_detect_record_states,
    ("POST", "/iot/devices/{device_id}/manual_trigger"): handle_manual_trigger,
}

def handle_default(event):
    return get_http_response(404, {"message": "Path Not Found"})
    
def lambda_handler(event, context):
    try:
        print("event:\n", event)
        method = event["httpMethod"]
        key = (method, event["resource"])
        payload = get_payload(event)
        print("payload:\n", payload)

        handler = KEY_TO_HANDLER.get(key, handle_default)
        return handler(payload)
    except Exception as e:
        import traceback
        traceback.print_exc()
        return get_http_response(500, {"message": str(e)})






