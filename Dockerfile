FROM ollama/ollama:latest

ENV DEBIAN_FRONTEND=noninteractive \
    OLLAMA_MODELS=/app/ollama_models \
    OLLAMA_NUM_PARALLEL=4 \
    OLLAMA_KEEP_ALIVE=-1 \
    AI_UPSELL_MODEL_PROVIDER=ollama \
    AI_UPSELL_MODEL=llama3.1:8b \
    AI_UPSELL_MODEL_BASE_URL=http://127.0.0.1:11434 \
    AI_UPSELL_TIMEOUT=35.0 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Install Python 3, venv, curl, and CA certificates
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv python3-pip curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create isolated Python virtual environment and install dependencies
COPY requirements.txt .
RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --upgrade pip \
    && /opt/venv/bin/pip install --no-cache-dir -r requirements.txt "runpod>=1.7.0"

# Pre-download llama3.1:8b (English-native 8B) directly into the image for fast FlashBoot cold starts
RUN mkdir -p /app/ollama_models \
    && bash -c 'ollama serve > /tmp/ollama_build.log 2>&1 & OLLAMA_PID=$!; \
        for i in $(seq 1 30); do curl -sf http://127.0.0.1:11434/api/tags >/dev/null && break; sleep 1; done; \
        ollama pull llama3.1:8b; \
        kill $OLLAMA_PID 2>/dev/null || true; \
        wait $OLLAMA_PID 2>/dev/null || true'

# Copy AI upsell service code
COPY app.py config.py llm_client.py models.py start_service.py rp_handler.py start_serverless.sh ./
RUN chmod +x /app/start_serverless.sh

# Override ollama/ollama default entrypoint so our startup script runs
ENTRYPOINT []
CMD ["/app/start_serverless.sh"]
