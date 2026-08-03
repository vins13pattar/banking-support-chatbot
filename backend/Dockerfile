FROM langchain/langgraph-api:0.11.2-py3.12-wolfi@sha256:b901c146c54f6a018f08daa25b12cc261d151d4164556727eca6d14d11fb0db5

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
