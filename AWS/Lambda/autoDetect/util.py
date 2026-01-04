import json

def get_http_response(statusCode, body):
    return {
        "statusCode": statusCode,
        "body": json.dumps(body)
    }