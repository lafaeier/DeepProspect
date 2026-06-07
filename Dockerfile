FROM python:3.11-slim

# LibreOffice 用于 docx → PDF 转换
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer \
    chromium \
    chromium-driver \
    && rm -rf /var/lib/apt/lists/*

# ChromeDriver 路径供 snapshot_selenium 使用
ENV CHROME_DRIVER_PATH=/usr/bin/chromedriver

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 预下载 fastembed 嵌入模型
RUN python -c "from fastembed import TextEmbedding; TextEmbedding(model_name='BAAI/bge-small-en-v1.5')"

COPY . .

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
