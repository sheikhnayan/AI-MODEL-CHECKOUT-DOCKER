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

# Pre-warm qwen2.5:7b in the background so RunPod handler comes online in ~4 seconds (no 99s startup block)
echo "[CartVIP Serverless] Warming up model ${AI_UPSELL_MODEL:-qwen2.5:7b} in background..."
curl -sf http://127.0.0.1:11434/api/generate \
    -d "{\"model\":\"${AI_UPSELL_MODEL:-qwen2.5:7b}\",\"prompt\":\"hi\",\"stream\":false,\"keep_alive\":-1}" \
    > /dev/null 2>&1 &

echo "[CartVIP Serverless] Starting RunPod handler..."
exec python3 -u rp_handler.py
