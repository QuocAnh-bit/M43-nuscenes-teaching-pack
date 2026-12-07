FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System libs required for headless OpenCV & Pillow
RUN apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 libgl1 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/requirements.txt
RUN pip install --upgrade pip \
    && pip install -r /app/requirements.txt \
    && pip install opencv-python-headless

COPY converter /app/converter
COPY tools /app/tools
COPY instructions /app/instructions
COPY qa /app/qa

EXPOSE 8765

CMD ["python", "tools/m43_studio.py", "--host", "0.0.0.0", "--port", "8765", "--no-browser"]
