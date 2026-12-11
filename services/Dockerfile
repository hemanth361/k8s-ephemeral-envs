# One image for all five QualityGate services; the chart picks the app per Deployment
# with `uvicorn --app-dir /app/<service>`. One image means one build and one `kind load`.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN pip install --no-cache-dir fastapi==0.115.* uvicorn==0.32.* httpx==0.27.* python-multipart==0.0.* \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY auth /app/auth
COPY catalog /app/catalog
COPY orders /app/orders
COPY payments /app/payments
COPY web /app/web
USER 10001
EXPOSE 8000
