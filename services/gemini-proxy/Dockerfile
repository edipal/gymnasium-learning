FROM python:3.12-slim

WORKDIR /app

# ffmpeg converts Gemini TTS WAV output to MP3/Opus when requested by Open WebUI
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --no-create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

USER appuser

EXPOSE 5051

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "5051", "--workers", "1"]
