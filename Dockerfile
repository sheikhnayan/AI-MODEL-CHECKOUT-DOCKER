FROM runpod/pytorch:2.4.0-py3.11-cuda12.4.1-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive \
    OLLAMA_MODELS=/app/ollama_models \
    OLLAMA_NUM_PARALLEL=4 \
    OLLAMA_KEEP_ALIVE=-1 \
    AI_UPSELL_MODEL_PROVIDER=ollama \
    AI_UPSELL_MODEL=qwen2.5:3b \
    AI_UPSELL_MODEL_BASE_URL=http://127.0.0.1:11434 \
    AI_UPSELL_TIMEOUT=35.0

WORKDIR /app

# Install curl, zstd, and Ollama
RUN apt-get update && apt-get install -y --no-install-recommends curl zstd ca-certificates \
    && curl -fsSL https://ollama.com/install.sh | sh \
    && rm -rf /var/lib/apt/lists/*

# Pre-download qwen2.5:3b directly into the image for fast FlashBoot cold starts
RUN mkdir -p /app/ollama_models \
    && ollama serve > /tmp/ollama_build.log 2>&1 & \
    sleep 5 \
    && ollama pull qwen2.5:3b \
    && pkill -f "ollama serve" || true

# Install Python dependencies + RunPod SDK
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt runpod>=1.7.0

# Copy AI upsell service code
COPY app.py config.py llm_client.py models.py start_service.py rp_handler.py start_serverless.sh ./
RUN chmod +x /app/start_serverless.sh

CMD ["/app/start_serverless.sh"]
