FROM python:3.13-slim
WORKDIR /srv
COPY api/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY api/ api/
RUN useradd --create-home app
USER app
# Cloud Run and Render both tell the container its port through $PORT.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
