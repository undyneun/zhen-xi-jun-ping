import boto3, json
lambda_client = boto3.client('lambda')

def run_AI_model_detect(s3_image_path, s3_save_path):
    response = lambda_client.invoke(
        FunctionName='zhen-xi-jun-ping-MLmodel',
        # RequestResponse 為同步呼叫
        InvocationType='RequestResponse', 
        Payload=json.dumps({
            'image_key': s3_image_path,
            "s3_save_path": s3_save_path
        }),
    )
    # 解析回傳內容
    response_payload = response['Payload'].read().decode('utf-8')
    result = json.loads(response_payload)
    
    # 檢查是否有 FunctionError
    if 'FunctionError' in response:
        print(f"❌ 被呼叫的 Lambda 發生錯誤: {response['FunctionError']}")
        print(f"錯誤詳情: {result}")
        raise Exception("ML Model Lambda Failed")
        
    print(f"✅ Lambda 執行成功，回傳: {result}")
    return result