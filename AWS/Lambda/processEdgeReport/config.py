SUCCESS_STATUS = "success"
GET_EDGE_PHOTO_FILENAME = lambda id, curSec: f"edge_{id}_{curSec}.jpg"
GET_AI_PHOTO_FILENAME = lambda UUID: f"LIME_result_{UUID}.jpg"
GET_S3_PHOTO_URL = lambda fname: f"https://zhen-xi-jun-ping.s3.ap-northeast-1.amazonaws.com/{fname}"