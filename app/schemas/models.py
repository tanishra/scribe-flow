from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict

from pydantic import BaseModel, Field

SectionType = Literal[
    "introduction",
    "core_concept",
    "implementation",
    "advanced_insight",
    "comparison",
    "case_study",
    "common_mistakes",
    "testing_observability",
    "conclusion",
]


class Task(BaseModel):
    id: int
    title: str
    section_type: SectionType = "core_concept"
    goal: str = Field(..., description="One sentence describing what the reader should be able to do/understand after this section.")
    bullets: List[str] = Field(..., description="3-6 concrete, non-overlapping subpoints to cover in this section.", min_length=3, max_length=6)
    target_words: int = Field(
        ...,
        ge=120,
        le=450,
        description="Target word count for this section (120 - 450).",
    )
    tags: List[str] = Field(default_factory=list)
    requires_research: bool = False
    requires_citation: bool = False
    requires_code: bool = False
    psychological_hook: Optional[str] = None
    storytelling_or_analogy_angle: Optional[str] = None

class Plan(BaseModel):
    blog_title: str
    reasoning: str = Field(..., description="Strategic reasoning for the blog architecture.")
    audience: str = Field(..., description="Who this blog is for.")
    tone: str = Field(..., description="Writing tone (e.g. practical, crisp).")
    blog_kind: Literal["explainer", "tutorial", "news_roundup", "comparison", "system_design"] = "explainer"
    constraints: List[str] = Field(default_factory=list)
    tasks: List[Task]

class EvidenceItem(BaseModel):
    title: str
    url: str
    published_at: Optional[str] = None
    snippet: Optional[str] = None
    source: Optional[str] = None

class RouterDecision(BaseModel):
    reasoning: str = Field(..., description="Decision reasoning for routing and search query generation.")
    needs_research: bool = False
    mode: Literal['open_book', 'closed_book', 'hybrid']
    queries: List[str] = Field(default_factory=list)

class EvidencePack(BaseModel):
    reasoning: str = Field(..., description="Synthesis reasoning for research findings.")
    evidence: List[EvidenceItem] = Field(default_factory=list)

class ImageSpec(BaseModel):
    placeholder: str = Field(..., description="e.g. [[IMAGE_1]]")
    filename: str = Field(..., description="Save under images/, e.g. qkv_flow.png")
    alt: str
    caption: str
    prompt: str = Field(..., description="Prompt to send to the image model.")
    size: Literal["1024x1024", "1024x1536", "1536x1024"] = "1024x1024"
    quality: Literal["low", "medium", "high"] = "medium"

class GlobalImagePlan(BaseModel):
    md_with_placeholders: str
    images: List[ImageSpec] = Field(default_factory=list)

class ImageDecision(BaseModel):
    task_id: int = Field(..., description="The ID of the section where the image should be placed.")
    placeholder: str = Field(..., description="e.g. [[IMAGE_1]]")
    filename: str = Field(..., description="Descriptive filename ending in .png")
    alt: str = Field(..., description="Short descriptive alt text.")
    caption: str = Field(..., description="Helpful caption for the reader.")
    prompt: str = Field(..., description="Detailed prompt for the image model.")

class ImageDecisionList(BaseModel):
    decisions: List[ImageDecision] = Field(default_factory=list)

class ImageTask(BaseModel):
    spec: ImageSpec
    topic: str

class SEOData(BaseModel):
    meta_description: str = Field(default="", description="SEO meta description (150-160 chars)")
    keywords: str = Field(default="", description="Comma-separated SEO keywords")
    slug: str = Field(default="", description="URL slug")
    keyword_clusters: List[str] = Field(default_factory=list)
    schema_markup: Dict[str, Any] = Field(default_factory=dict)

class State(TypedDict):
    topic: str
    user_id: int
    job_id: str
    user_tone: str
    mode: str
    needs_research: bool
    queries: List[str]
    # Use operator.add to ensure research evidence is preserved in the state
    evidence: Annotated[List[EvidenceItem], operator.add] 
    plan: Optional[Plan]
    sections: List[tuple[int, str]]
    merged_md: str
    edited_md: str
    quality: Dict[str, Any]
    md_with_placeholders: str
    image_specs: List[dict]
    image_results: Annotated[List[tuple[str, str, bool, int]], operator.add]
    seo: Dict[str, str]
    final: str
    thought: str


class ReactAction(BaseModel):
    action: Literal["search", "finish"] = "finish"
    query: Optional[str] = None
    reasoning: str = ""
