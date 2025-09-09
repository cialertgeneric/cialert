import sys
import os

# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../../")))

from pydantic import BaseModel, Field
from typing import List, Optional, Tuple, Literal
from datetime import date, datetime

# ---------------------------
# Pydantic AlertRequest model
# ---------------------------
class AlertRequest(BaseModel):
    topic: str = Field(..., min_length=1)         # e.g., "Oncology drug approvals"
    companies: Optional[List[str]] = []           # e.g., ["Pfizer", "Novartis"]
    domains: Optional[List[str]] = []             # e.g., ["fda.gov", "ema.europa.eu"]
    classes: Optional[List[str]] = []             # e.g., ["Regulatory", "Clinical Trial"]
    max_results: Optional[int] = 10

    # --- Pharma/Drug-specific fields ---
    drug_names: Optional[List[str]] = []          # e.g., ["Keytruda", "Opdivo"]
    indications: Optional[List[str]] = []         # e.g., ["Lung cancer", "Diabetes"]
    trial_phases: Optional[List[str]] = []        # e.g., ["Phase 1", "Phase 3"]
    regions: Optional[List[str]] = []             # e.g., ["US", "EU", "APAC"]
    event_types: Optional[List[str]] = []         # e.g., ["Approval", "Licensing", "Trial Readout"]

    # --- New: Execution Frequency ---
    frequency: Literal["1h", "2h", "3h", "4h", "8h", "24h", "weekly"] = "24h"
    change_id: Optional[str]
#    alert_type: Optional[str] # e.g. "market", "fda", "ema"

# --- Prompt 1: NewsArticle ---
class NewsArticle(BaseModel):
    title: str
    url: str
    published_at: str
    source: str
    summary: str
    company_mentions: List[str]
    score: Optional[float] = None
    contents: Optional[str] = None

# --- Prompt 2: CIAlert ---
class CIAlert(BaseModel):
    date: str
    company: str
    item: str
    item_class: str
    category: str
    event_type: List[str]
    confidence_score: float = Field(..., ge=0.0, le=10.0)
    summary: str
    source: str  # ← changed from HttpUrl to str
    version: int = 1
    tags: Optional[List[str]] = []
    risk_flags: Optional[List[str]] = []
    is_critical: bool = False
    url: str
    alert_type: str

# --- Prompt 3: Validation ---
class ValidationResult(BaseModel):
    company: str
    item: str
    category: str
    source_valid: bool
    source_reason: Optional[str] = None
    config_match: bool
    config_reason: Optional[str] = None

# --- Unified Workflow State ---
class CIWorkflowState(BaseModel):
    alert_request: Optional[AlertRequest] = None
    search_query: Optional[List[str]] = None
    #search_results: Optional[str] = None
    articles: Optional[List[NewsArticle]] = []
    extracted_alerts: Optional[List[CIAlert]] = []
    validated_alerts: Optional[List[Tuple[CIAlert, ValidationResult]]] = []

class AlertSummaryConfig(BaseModel):
    """Configuration model for generating CI alert summaries."""
    selected_alerts: List[dict] = Field(..., description="List of selected alerts to summarize")
    prompt_text: str = Field(..., description="Customizable system prompt template")
    use_stored_kb: bool = Field(default=True, description="Whether to enrich with Stored Knowledge Base")
    use_custom_kb: bool = Field(default=True, description="Whether to enrich with Custom Knowledge Base")
    generated_at: datetime = Field(default_factory=datetime.now, description="Timestamp when config was created")
    stored_kb: Optional[str] = None
    custom_kb: Optional[str] = None
    crawled_articles: Optional[List[str]] = []
    final_prompt: Optional[str] = None
    report_text: Optional[str] = None
    refine_prompt: Optional[str] = None
    report_pdf_link: Optional[str] = None

from pydantic import BaseModel, Field
from typing import List
from datetime import datetime

# --- Model ---
class CIReportRecord(BaseModel):
    company: str
    item: str
    item_class: str
    generated_time: datetime
    report_pdf_link: str

class Prompt(BaseModel):
    name: str = Field(..., description="Unique name of the prompt, acts as primary key")
    content: str = Field(..., description="The actual text content of the prompt")
    created_at: datetime = Field(..., description="Timestamp when the prompt was created")


class PromptList(BaseModel):
    prompts: List[Prompt]


