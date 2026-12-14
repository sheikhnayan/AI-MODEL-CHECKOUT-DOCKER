from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

class PackageSummary(BaseModel):
    id: int
    name: str
    package_type: str = "table"
    description: Optional[str] = None
    unit_price: float
    is_multiple: bool
    max_capacity: Optional[int] = None
    guests_per_table: Optional[int] = None
    is_eligible: bool = True
    ineligibility_reason: Optional[str] = None
    exceeds_capacity: bool = False
    fits_budget: bool = True
    extra_guests_needed: int = 0
    extra_guest_addon_available: bool = False
    subtotal: float
    grand_total: float
    price_difference: float = 0.0
    benefits: List[str] = Field(default_factory=list)
    available_addons: List[Dict[str, Any]] = Field(default_factory=list)
    empirical_top_addons: List[Dict[str, Any]] = Field(default_factory=list)

class VenueSummary(BaseModel):
    name: str
    slug: str

class ContextData(BaseModel):
    guests: Optional[int] = None
    event_date: Optional[str] = None
    day_of_week: Optional[str] = None
    budget: Optional[float] = None
    preference: Optional[str] = None

class ConversationTurn(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    message: str = Field(..., max_length=2000)
    context: Optional[ContextData] = None
    history: List[ConversationTurn] = Field(default_factory=list)
    venue: VenueSummary
    current_package_id: Optional[int] = None
    packages: List[PackageSummary] = Field(default_factory=list)

class ChatResponse(BaseModel):
    success: bool = True
    intent: str = "general"
    guests: Optional[int] = None
    event_date: Optional[str] = None
    budget: Optional[float] = None
    preference: Optional[str] = None
    clarification_needed: bool = False
    clarification_question: Optional[str] = None
    recommended_package_ids: List[int] = Field(default_factory=list)
    best_match_within_budget: Optional[int] = None
    premium_upgrade_within_budget: Optional[int] = None
    premium_option_above_budget: Optional[int] = None
    affordable_alternative: Optional[int] = None
    recommendations_by_category: Optional[dict] = None
    incremental_upgrade: Optional[dict] = None
    explanation: Optional[str] = None
    comparison_summary: Optional[str] = None
    reply: str
    model_used: Optional[str] = None

class HealthResponse(BaseModel):
    status: str
    service: str = "cartvip-ai-upsell-service"
    model_provider: str
    model: str
    ollama_available: bool

