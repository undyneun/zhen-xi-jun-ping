# 使用 AWS 官方的 Python 3.12 Lambda Base Image
FROM public.ecr.aws/lambda/python:3.12

# 設定 matplotlib 的緩存目錄指向可寫入的 /tmp (如果有用 matplotlib 的話)
ENV MPLCONFIGDIR=/tmp


# === [新增] 安裝系統層級的編譯工具 ===
# Amazon Linux 2023 (AL2023) 使用 dnf
RUN dnf update -y && \
    dnf install -y gcc gcc-c++ python3-devel make && \
    dnf clean all

# 1. 複製 requirements.txt
COPY requirements.txt ${LAMBDA_TASK_ROOT}

# 2. 安裝套件
# --no-cache-dir 可以減少映像檔大小
RUN pip install --no-cache-dir -r requirements.txt

# 新增這行
RUN dnf install -y mesa-libGL

# 3. 複製 程式碼 和 模型檔案 到容器內
COPY app.py ${LAMBDA_TASK_ROOT}
COPY beetle_scaler.joblib ${LAMBDA_TASK_ROOT}
COPY beetle_svm_model.joblib ${LAMBDA_TASK_ROOT}
COPY class_names.json ${LAMBDA_TASK_ROOT}

# 4. 設定 Lambda 的啟動點 (檔名.函式名)
CMD [ "app.lambda_handler" ]