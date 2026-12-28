FROM alpine:3.23 AS packages
RUN apk upgrade --no-cache && apk add --no-cache python3 py3-pip
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 FOODAPP_MODE=demo
COPY requirements-demo.txt requirements-container.txt ./
RUN python3 -m pip install --disable-pip-version-check --no-cache-dir --target=/opt/deps -r requirements-container.txt
FROM alpine:3.23
RUN apk upgrade --no-cache && apk add --no-cache python3 && ln -s /usr/bin/python3 /usr/local/bin/python
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 FOODAPP_MODE=demo PYTHONPATH=/opt/deps PATH="/opt/deps/bin:$PATH"
WORKDIR /app
COPY --from=packages /opt/deps /opt/deps
COPY requirements-demo.txt requirements-container.txt ./
COPY App.py ./
COPY core/search.py core/itinerary.py core/telemetry.py core/providers.py ./core/
COPY services/tomtom_service.py ./services/
COPY demo/__init__.py demo/api.py demo/main.py demo/places.json ./demo/
USER 10001:10001
EXPOSE 5000
HEALTHCHECK --interval=10s --timeout=3s --start-period=8s --retries=3 \
    CMD ["python3", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:5000/health/ready', timeout=2).close()"]
CMD ["python3", "-m", "gunicorn", "--workers", "1", "--worker-class", "gthread", "--threads", "8", "--bind", "0.0.0.0:5000", "--worker-tmp-dir", "/tmp", "App:app"]
