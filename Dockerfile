FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home --uid 10001 association && mkdir -p /data /app/staticfiles && chown association:association /data /app/staticfiles
USER association
ENV STATE_DIR=/data
CMD ["sh","deploy/start.sh"]
