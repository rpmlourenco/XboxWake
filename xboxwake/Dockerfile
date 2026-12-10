FROM python:3.13-alpine3.22 AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app
RUN apk add --no-cache iw iproute2 libpcap tini \
    && pip install --no-cache-dir paho-mqtt==2.1.0
WORKDIR /app
COPY src/ /app/
ENTRYPOINT ["/sbin/tini", "--", "python", "-m", "xboxwake"]
FROM runtime AS test
COPY tests/ /tests/
ENTRYPOINT ["python", "-m", "unittest", "discover", "-s", "/tests", "-v"]
FROM runtime AS production
