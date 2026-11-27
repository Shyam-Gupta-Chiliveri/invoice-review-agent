FROM python:3.12-alpine

LABEL org.opencontainers.image.title="Quellberg Invoice Review" \
      org.opencontainers.image.description="Invoice review app. The page opens directly; there is no login" \
      org.opencontainers.image.source="https://github.com/Shyam-Gupta-Chiliveri/invoice-review-agent"

WORKDIR /srv/site
COPY index.html ./
COPY vendor ./vendor
COPY data ./data
COPY deploy/server.py /srv/server.py

ENV SITE_ROOT=/srv/site PORT=80
EXPOSE 80

HEALTHCHECK --interval=15s --timeout=3s --start-period=5s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1/healthz')" || exit 1

CMD ["python", "/srv/server.py"]
