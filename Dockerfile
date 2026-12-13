FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=5000

WORKDIR /app

# Install headless OpenCV and Python dependencies for cloud containers
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    sed 's/^opencv-contrib-python\b/opencv-contrib-python-headless/' requirements.txt > /tmp/requirements-docker.txt && \
    pip install --no-cache-dir -r /tmp/requirements-docker.txt && \
    rm -f /tmp/requirements-docker.txt

COPY . .

EXPOSE 5000

CMD ["sh", "-c", "gunicorn app:app --bind 0.0.0.0:${PORT:-5000} --workers 1 --threads 4 --timeout 120"]
