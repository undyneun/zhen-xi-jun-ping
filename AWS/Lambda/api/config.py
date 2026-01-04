GET_CONNECT_DEVICE_TOPIC = lambda device_id: f"device/{device_id}/command/connect"
GET_AI_PHOTO_FILENAME = lambda UUID: f"LIME_result_{UUID}.jpg"
GET_S3_PHOTO_URL = lambda fname: f"https://zhen-xi-jun-ping.s3.ap-northeast-1.amazonaws.com/{fname}"