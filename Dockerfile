# Receipts server: REST API + MCP endpoint (/mcp) + pages. Streamlit page is deployed separately (Streamlit Cloud).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    RECEIPTS_DATA_DIR=/data PORT=8000

WORKDIR /app
COPY pyproject.toml README.md ./
COPY receipts ./receipts
# Editable install so the package finds the stored briefs, test cases and results next to it in /app.
RUN pip install -e ".[server]" && useradd --create-home --uid 10001 receipts && mkdir -p /data && chown receipts /data
COPY eval ./eval
COPY briefs ./briefs
COPY results ./results

USER receipts
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/healthz',timeout=4)"
CMD ["sh", "-c", "uvicorn receipts.server.api:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips '*'"]
