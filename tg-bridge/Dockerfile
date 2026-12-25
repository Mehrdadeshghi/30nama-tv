# 30nama Telegram bridge (see README.md). Small image: Python + Telethon (+cryptg for fast decryption) + aiohttp.
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
ENV DATA_DIR=/data PORT=8090 PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8090
CMD ["python", "app.py"]
