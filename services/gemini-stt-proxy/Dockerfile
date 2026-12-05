FROM python:3.12-slim

WORKDIR /app

RUN useradd --system --no-create-home --shell /usr/sbin/nologin appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .

USER appuser

EXPOSE 5051

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "5051", "--workers", "1"]
