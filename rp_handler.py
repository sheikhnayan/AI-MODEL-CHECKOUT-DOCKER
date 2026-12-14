import json
import logging
import urllib.request
import runpod
from models import ChatRequest
from llm_client import LLMClient, OllamaUnavailableError, OllamaTimeoutError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [ai-upsell-serverless] %(message)s"
)
logger = logging.getLogger("ai_upsell_serverless")

client = LLMClient()


def run_direct_messages(messages, options=None):
    """
    Plain-text conversational inference driven by Laravel prompts.
    Eliminates JSON formatting crashes and allows prompt updates in Laravel without Docker rebuilds.
    """
    opts = {
        "temperature": 0.45,
        "top_p": 0.9,
        "repeat_penalty": 1.1,
        "num_predict": 380,
        "num_ctx": 8192,
    }
    if isinstance(options, dict):
        opts.update(options)

    payload = {
        "model": client.model_name,
        "messages": messages,
        "stream": False,
        "keep_alive": -1,
        "options": opts,
    }

    url = f"{client.base_url}/api/chat"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "CartVIP-AiUpsell/2.0"},
    )
    with urllib.request.urlopen(req, timeout=client.timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        reply_text = (body.get("message") or {}).get("content", "").strip()
        return {
            "success": True,
            "reply": reply_text,
            "model_used": client.model_name,
        }


def handler(job):
    """RunPod Serverless handler supporting both direct plain-text messages and legacy structured ChatRequest."""
    job_input = job.get("input") or {}

    if job_input.get("health_check"):
        return {
            "status": "ok" if client.check_health() else "degraded",
            "ollama_available": client.check_health(),
            "model": client.model_name,
        }

    # Mode 1: Direct plain-text messages driven by Laravel (zero JSON-schema crashes, zero rebuilds for prompt edits)
    if job_input.get("mode") == "direct_messages" and isinstance(job_input.get("messages"), list):
        try:
            return run_direct_messages(job_input["messages"], job_input.get("options"))
        except Exception as e:
            logger.exception("Direct messages inference error: %s", e)
            return {"success": False, "error": str(e), "code": "SERVICE_ERROR"}

    # Mode 2: Legacy structured ChatRequest (backwards compatible)
    try:
        request = ChatRequest(**job_input)
        response = client.generate_concierge_response(request)
        return response.model_dump() if hasattr(response, "model_dump") else response.dict()
    except OllamaUnavailableError as e:
        logger.error("Ollama unavailable: %s", e)
        return {"success": False, "error": str(e), "code": "MODEL_UNAVAILABLE"}
    except OllamaTimeoutError as e:
        logger.warning("Ollama timeout: %s", e)
        return {"success": False, "error": str(e), "code": "MODEL_TIMEOUT"}
    except Exception as e:
        logger.exception("Unexpected error in serverless handler: %s", e)
        return {"success": False, "error": str(e), "code": "SERVICE_ERROR"}


if __name__ == "__main__":
    runpod.serverless.start({"handler": handler})
