FROM python:3.13-alpine3.22 AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app
RUN apk add --no-cache iw iproute2-minimal libpcap tini tzdata
WORKDIR /app
COPY src/ /app/
COPY icon.png /app/xboxwake/static/icon.png
ENTRYPOINT ["/sbin/tini", "--", "python", "-m", "xboxwake"]
FROM runtime AS test
COPY tests/ /tests/
ENTRYPOINT ["python", "-m", "unittest", "discover", "-s", "/tests", "-v"]
FROM runtime AS production
