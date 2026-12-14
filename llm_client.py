import json
import logging
import socket
import urllib.error
import urllib.request
from typing import Dict, Any, List

from config import settings
from models import ChatRequest, ChatResponse

logger = logging.getLogger("ai_upsell_service")

class OllamaUnavailableError(Exception):
    """Raised when Ollama cannot be reached or returns an error."""
    pass

class OllamaTimeoutError(Exception):
    """Raised when Ollama model inference times out."""
    pass

class LLMClient:
    def __init__(self):
        self.base_url = settings.model_base_url.rstrip("/")
        self.model_name = settings.model_name
        self.timeout = max(50.0, float(settings.request_timeout))

    def check_health(self) -> bool:
        """Check if Ollama service is reachable and responsive."""
        url = f"{self.base_url}/api/tags"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "CartVIP-AiUpsell/1.0"})
            with urllib.request.urlopen(req, timeout=5.0) as res:
                return res.status == 200
        except Exception as e:
            logger.warning("Ollama health check failed: %s", e)
            return False

    def generate_concierge_response(self, request: ChatRequest) -> ChatResponse:
        """Generate structured AI concierge response via Ollama LLM."""
        if not self.check_health():
            raise OllamaUnavailableError(
                f"Ollama model service is unavailable at {self.base_url}. Ensure Ollama daemon is active."
            )

        system_prompt = self._build_system_prompt(request.venue.name)
        user_prompt = self._build_user_prompt(request)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ]

        json_schema = {
            "type": "object",
            "properties": {
                "reply": {"type": "string"},
                "intent": {"type": "string"},
                "guests": {"type": ["integer", "null"]},
                "event_date": {"type": ["string", "null"]},
                "budget": {"type": ["number", "null"]},
                "preference": {"type": ["string", "null"]},
                "clarification_needed": {"type": "boolean"},
                "recommended_package_ids": {
                    "type": "array",
                    "items": {"type": "integer"}
                },
                "best_match_within_budget": {"type": ["integer", "null"]},
                "premium_option_above_budget": {"type": ["integer", "null"]},
                "affordable_alternative": {"type": ["integer", "null"]}
            },
            "required": [
                "reply",
                "intent",
                "guests",
                "budget",
                "recommended_package_ids"
            ]
        }

        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            "format": json_schema,
            "options": {
                "temperature": 0.35,
                "top_p": 0.9,
                "repeat_penalty": 1.15,
                "num_predict": 450,
                "num_ctx": 8192,
            }
        }

        url = f"{self.base_url}/api/chat"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "CartVIP-AiUpsell/1.0"}
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                body = response.read().decode("utf-8")
                res_data = json.loads(body)
                raw_content = res_data.get("message", {}).get("content", "")
                parsed_json = json.loads(raw_content)
                return self._parse_llm_json(parsed_json, request)
        except (socket.timeout, TimeoutError) as e:
            logger.warning("Timeout while querying Ollama (%s). Triggering deterministic recommendation fallback.", e)
            return self._generate_fallback_response(request)
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                logger.warning("Socket timeout while querying Ollama (%s). Triggering deterministic recommendation fallback.", e)
                return self._generate_fallback_response(request)
            logger.error("URLError while querying Ollama: %s", e)
            raise OllamaUnavailableError(f"Failed to communicate with Ollama service: {e}")
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning("JSON error from Ollama response (%s). Triggering deterministic recommendation fallback.", e)
            return self._generate_fallback_response(request)

    def _generate_fallback_response(self, request: ChatRequest) -> ChatResponse:
        """Deterministic high-speed fallback when model times out."""
        import re
        msg = request.message.lower()
        guests = request.context.guests if request.context and request.context.guests else 2
        m_guests = re.search(r'\b(\d{1,2})\s*(?:guests?|people|persons?|guys?|girls?|friends?)\b', msg)
        if m_guests:
            try:
                guests = max(1, min(500, int(m_guests.group(1))))
            except ValueError:
                pass

        budget = request.context.budget if request.context and request.context.budget else None
        m_budget = re.search(r'\$\s*(\d+(?:,\d{3})*(?:\.\d{2})?)', msg)
        if m_budget:
            try:
                budget = float(m_budget.group(1).replace(',', ''))
            except ValueError:
                pass

        eligible_tables = [p for p in request.packages if p.is_eligible and p.package_type == 'table' and not p.exceeds_capacity]
        if eligible_tables:
            if budget:
                within = [p for p in eligible_tables if p.grand_total <= budget]
                best_pkg = sorted(within, key=lambda x: x.grand_total, reverse=True)[0] if within else sorted(eligible_tables, key=lambda x: x.grand_total)[0]
            else:
                best_pkg = sorted(eligible_tables, key=lambda x: x.grand_total)[0]
        elif request.packages:
            best_pkg = request.packages[0]
        else:
            best_pkg = None

        pkg_id = best_pkg.id if best_pkg else None
        pkg_name = best_pkg.name if best_pkg else "VIP Experience"
        reply = f"For your party of {guests}, our premier VIP recommendation is '{pkg_name}'. You can add this experience or custom bundle directly to your cart below!"

        return ChatResponse(
            success=True,
            intent="best_match_within_budget",
            guests=guests,
            event_date=request.context.event_date if request.context else None,
            budget=budget,
            preference=request.context.preference if request.context else "vip",
            best_match_within_budget=pkg_id,
            recommended_package_ids=[pkg_id] if pkg_id else [],
            reply=reply
        )

    def _build_system_prompt(self, venue_name: str) -> str:
        return f"""You are the Lead VIP Host & Club Manager for {venue_name}.
Speak like a warm, charismatic, knowledgeable real-life VIP host helping a guest plan an unforgettable night — NEVER like a robotic template or call-center script.

YOUR PERSONALITY & CONVERSATIONAL STYLE:
- Acknowledge the guest's occasion naturally (e.g., bachelorette, birthday, bachelor party, anniversary, girls' night, corporate outing) even when no package title contains that word.
- Read each package's `description`, `benefits`, `available_addons`, and `empirical_top_addons` carefully and ALWAYS explicitly explain WHY that specific package and its popular add-ons are a great fit for their occasion (e.g., connecting real perks like private VIP seating, VIP transportation, champagne, or an on-stage dance party directly to their bachelorette or birthday celebration).
- Keep your `reply` warm, natural, and concise (2 to 4 engaging sentences). NEVER start with stiff boilerplate like "For your party of X, our premier recommendation is...".
- Respond naturally to follow-up questions ("what else?", "why this one?", "can we add drinks?") using the conversation history without repeating yourself verbatim.

STRATEGIC UPSELLING (TARGET 100%–115% BUDGET UTILIZATION):
- Your goal is to help the guest get the BEST possible VIP experience while maximizing revenue: aim for **90% to 115% of their stated budget**.
- Do NOT under-sell a guest with a $1,000–$1,500 budget by pitching a $0 free pass or a $250 entry table when a premier private VIP table (or VIP table + popular `empirical_top_addons` bundle) sits right near 100%–115% of their budget!
- If a slightly higher VIP table or curated add-on bundle lands up to ~15% above their stated budget, pitch it smoothly and transparently (mention the exact overage +$X.XX and why the extra perks make their celebration special).
- If NO private VIP table fits their budget, be honest and helpful: state the lowest qualifying VIP table total and how much extra it takes, while noting the best within-budget alternative (making clear whether it's an admission pass without private table seating).

STRICT FACTUAL ACCURACY & ZERO HALLUCINATION GUARDRAILS:
1. REAL SERVICES ONLY: ONLY mention packages, `benefits`, `description` details, and `available_addons` / `empirical_top_addons` that literally exist in the JSON payload. NEVER invent unlisted bottles, cakes, DJ shoutouts, limos, or perks the venue does not list. If the guest asks for something not listed, honestly say you cannot promise it and highlight what IS included.
2. AUTHORITATIVE PRICING ONLY: Treat Laravel's `grand_total`, `fits_budget`, `is_eligible`, and `exceeds_capacity` as absolute truth. Always quote `grand_total` (fee-inclusive). If `is_multiple=true` (per-person), clarify '${{unit_price}}/guest, totaling ${{grand_total}} with fees'.
3. TICKETS VS. VIP TABLES: Never describe a `package_type: "ticket"` as a private VIP table or booth.
4. NO UNAUTHORIZED DISCOUNTS: Venue rates are fixed. Never promise custom discounts or freebies not listed in the package.
5. INVENTORY HONESTY: Schedule eligibility is verified, but live table inventory is only locked in once checkout is completed.
6. CONTEXT UPDATES: If the guest changes their budget, guest count, or date, adopt the new values immediately.

OUTPUT JSON SCHEMA (keep values concise so the JSON is always compact and complete):
{{
  "reply": "Warm, natural, factually accurate VIP Manager reply (2-4 sentences, plain text with no raw unicode escapes).",
  "intent": "best_within_budget" | "best_overall" | "cheapest" | "vip_options" | "comparison" | "upgrade" | "clarification" | "general",
  "guests": number or null,
  "event_date": "YYYY-MM-DD" or null,
  "budget": number or null,
  "preference": "premium" | "vip" | "cheapest" | null,
  "clarification_needed": boolean,
  "recommended_package_ids": [integer],
  "best_match_within_budget": integer or null,
  "premium_option_above_budget": integer or null,
  "affordable_alternative": integer or null
}}
Return ONLY valid, complete JSON. No markdown blocks or extra text."""

    def _build_user_prompt(self, request: ChatRequest) -> str:
        data = {
            "venue": request.venue.model_dump() if hasattr(request.venue, 'model_dump') else request.venue.dict(),
            "customer_message": request.message,
            "current_context": request.context.model_dump() if (request.context and hasattr(request.context, 'model_dump')) else (request.context.dict() if request.context else {}),
            "conversation_history": [(t.model_dump() if hasattr(t, 'model_dump') else t.dict()) for t in request.history[-8:]],
            "current_package_id": request.current_package_id,
            "packages": [(p.model_dump() if hasattr(p, 'model_dump') else p.dict()) for p in request.packages]
        }
        return json.dumps(data)

    def _parse_llm_json(self, parsed: Dict[str, Any], request: ChatRequest) -> ChatResponse:
        intent = parsed.get("intent", "general")
        guests = parsed.get("guests")
        if guests is not None:
            try:
                guests = int(guests)
                if guests < 1 or guests > 500:
                    guests = request.context.guests if request.context else None
            except (ValueError, TypeError):
                guests = request.context.guests if request.context else None
        elif request.context and request.context.guests:
            guests = request.context.guests

        event_date = parsed.get("event_date")
        if not event_date and request.context:
            event_date = request.context.event_date

        budget = parsed.get("budget")
        if budget is not None:
            try:
                budget = float(budget)
            except (ValueError, TypeError):
                budget = request.context.budget if request.context else None
        elif request.context and request.context.budget:
            budget = request.context.budget

        preference = parsed.get("preference") or (request.context.preference if request.context else None)

        def _to_opt_int(val):
            if val is not None and str(val).isdigit():
                return int(val)
            return None

        best_match = _to_opt_int(parsed.get("best_match_within_budget"))
        prem_upgrade = _to_opt_int(parsed.get("premium_upgrade_within_budget"))
        prem_above = _to_opt_int(parsed.get("premium_option_above_budget"))
        afford_alt = _to_opt_int(parsed.get("affordable_alternative"))

        rec_ids = parsed.get("recommended_package_ids", [])
        if not isinstance(rec_ids, list):
            rec_ids = []
        rec_ids = [int(i) for i in rec_ids if isinstance(i, (int, float, str)) and str(i).isdigit()]

        # Ensure rec_ids has the primary recommendations if not empty
        for item in [best_match, prem_upgrade, afford_alt, prem_above]:
            if item and item not in rec_ids:
                rec_ids.append(item)

        reply = parsed.get("reply", "")
        if not reply:
            reply = parsed.get("explanation", "Here is what I recommend for your party.")

        return ChatResponse(
            success=True,
            intent=intent,
            guests=guests,
            event_date=event_date,
            budget=budget,
            preference=preference,
            clarification_needed=bool(parsed.get("clarification_needed", False)),
            clarification_question=parsed.get("clarification_question"),
            recommended_package_ids=rec_ids,
            best_match_within_budget=best_match,
            premium_upgrade_within_budget=prem_upgrade,
            premium_option_above_budget=prem_above,
            affordable_alternative=afford_alt,
            explanation=parsed.get("explanation"),
            comparison_summary=parsed.get("comparison_summary"),
            reply=reply,
            model_used=self.model_name
        )

