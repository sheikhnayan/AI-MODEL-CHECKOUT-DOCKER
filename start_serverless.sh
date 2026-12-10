#!/bin/bash
set -e

echo "[CartVIP Serverless] Starting Ollama daemon..."
ollama serve > /tmp/ollama.log 2>&1 &

# Wait for Ollama API to be ready
for i in $(seq 1 30); do
    if curl -sf http://127.0.0.1:11434/api/tags > /dev/null 2>&1; then
        echo "[CartVIP Serverless] Ollama is ready."
        break
    fi
    sleep 1
done

# Pre-warm qwen2.5:3b into GPU VRAM before accepting jobs
echo "[CartVIP Serverless] Warming up model ${AI_UPSELL_MODEL:-qwen2.5:3b}..."
curl -sf http://127.0.0.1:11434/api/generate \
    -d "{\"model\":\"${AI_UPSELL_MODEL:-qwen2.5:3b}\",\"prompt\":\"hi\",\"stream\":false,\"keep_alive\":-1}" \
    > /dev/null 2>&1 || true

echo "[CartVIP Serverless] Starting RunPod handler..."
exec python3 -u rp_handler.py
