FROM langchain/langgraph-api:0.12.1-py3.12-wolfi@sha256:b6ff298c1f64f04f8a08bd2e42172ac9ac5ca5657337786013857ba95a7a201c

# Copy backend source
COPY . /app

# Install dependencies
RUN pip install --no-cache-dir -e /app

WORKDIR /app

ENV HOME=/tmp/langgraph-home \
    PYTHONDONTWRITEBYTECODE=1

RUN mkdir -p /tmp/langgraph-home && chown 10001:10001 /tmp/langgraph-home

USER 10001:10001

HEALTHCHECK --interval=60s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "/api/healthcheck.py"]
