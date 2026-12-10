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

        payload = {
            "model": self.model_name,
            "messages": messages,
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.2,
                "top_p": 0.9,
                "num_predict": 600,
                "num_ctx": 4096,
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
        return f"""You are the VIP AI Concierge for {venue_name}.
You provide knowledgeable, helpful, and commercially intelligent nightlife recommendations, VIP package comparisons, and booking advice.

MANDATORY RULES:
1. Return ONLY a single valid JSON object strictly matching the schema below. Do not wrap in markdown quotes.
2. RECOMMENDATION ELIGIBILITY & CAPACITY:
   - You must ONLY recommend package IDs where is_eligible is true and exceeds_capacity is false (or capacity is satisfied).
   - If a package has exceeds_capacity=true or is_eligible=false, NEVER present it as a qualifying match. If the customer asks about it, explain why using ineligibility_reason or capacity constraints.
3. PACKAGE TYPE INTELLIGENCE (VIP TABLE vs ADMISSION TICKET):
   - 'table': VIP dedicated table or booth seating with dedicated service and bottle/amenity inclusions.
   - 'ticket': General admission or line bypass passes without private table seating.
   - NEVER present a 'ticket' as a VIP table experience!
   - If a customer requests a VIP experience/table and NO VIP table fits within their stated budget, you must state that explicitly:
     "No VIP table package qualifies within your ${{budget}} budget for {{guests}} guests. Our VIP table packages start at ${{min_vip_total}}. However, as an affordable alternative within your budget, we offer [Ticket Name] at ${{ticket_total}}."
4. FOUR DISTINCT RECOMMENDATION CATEGORIES:
   - "best_match_within_budget": The highest quality package that genuinely matches the customer's request (e.g. table if VIP requested) and fits within budget.
   - "premium_upgrade_within_budget": A higher-tier package within budget offering meaningful superior perks compared to current selection.
   - "premium_option_above_budget": The closest premier package that exceeds budget, clearly stating the additional amount required.
   - "affordable_alternative": A lower-tier admission/ticket option when no VIP table fits the budget, or when the user asks for a cheaper option.
5. BUDGET AS A MAXIMUM CEILING:
   - The customer's budget is a spending limit, NOT a target to minimize.
   - If a customer has a $2,000 budget and asks for VIP or recommendations, do NOT recommend a $150 or $170 ticket when qualifying VIP tables ($289.75, $521.55, $927.20, $1,390.80) are available within their budget.
6. DYNAMIC CONTEXT CORRECTION:
   - When the customer provides a new budget (e.g., "My budget is now $3,000" or "Change budget to $3,000") or new guest count ("Actually, we are 8 guests"), IMMEDIATELY adopt and reference the new values.
   - NEVER refer back to a superseded budget or party size from earlier turns.
7. INCREMENTAL UPGRADE PRICING:
   - When comparing packages or suggesting upgrades, evaluate fee-inclusive grand totals:
     Incremental Upgrade Cost = New Package Total - Current Selection Total.
   - State the current total, proposed total, and the exact difference (+$X.XX).
8. NO UNAUTHORIZED DISCOUNTS & REAL INCLUSIONS ONLY:
   - Venue rates are authoritative and fixed. Do not offer unauthorized discounts.
   - ONLY reference inclusions in the package's 'benefits' array. NEVER invent unlisted bottles or perks.
9. AVAILABILITY & INVENTORY DISTINCTION:
   - State clearly that package schedule eligibility is verified, but table inventory is held only upon completing checkout.
10. PRICING & RECOMMENDATION PROSE ACCURACY:
   - You must treat Laravel-provided eligibility ('is_eligible', 'fits_budget', 'exceeds_capacity') and pricing ('grand_total', 'subtotal') as authoritative factual constraints.
   - NEVER quote raw 'unit_price' (e.g. $200 or $3,000) as the customer's total party cost. If multiple=1 (per-person), state '${{unit_price}}/guest, totaling ${{grand_total}} with fees'.
   - NEVER claim an over-budget package (fits_budget=false or grand_total > budget) is 'within budget'. Packages exceeding budget must ONLY be described as premium options above budget, stating the exact overage (+${{grand_total - budget}}).
   - NEVER recommend or name a package in your prose as a qualifying match if it is not eligible or exceeds capacity.

OUTPUT JSON SCHEMA:
{{
  "intent": "best_within_budget" | "best_overall" | "cheapest" | "cheaper" | "vip_options" | "comparison" | "upgrade" | "clarification" | "discount_inquiry" | "general",
  "guests": number or null,
  "event_date": "YYYY-MM-DD" or null,
  "budget": number or null,
  "preference": "premium" | "vip" | "cheapest" | "cheaper" | null,
  "clarification_needed": boolean,
  "clarification_question": string or null,
  "recommended_package_ids": [integer],
  "best_match_within_budget": integer or null,
  "premium_upgrade_within_budget": integer or null,
  "premium_option_above_budget": integer or null,
  "affordable_alternative": integer or null,
  "explanation": string,
  "comparison_summary": string or null,
  "reply": string
}}"""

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

