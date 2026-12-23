"""Shared style, terminology, and image-direction guidance."""

STYLE_GUIDE = """\
- Write as one coherent expert voice, not a collection of separate mini-essays.
- Open with a concrete tension, question, or claim; close with a decision framework.
- Prefer specific examples, trade-offs, failure modes, and measurable outcomes.
- Use short paragraphs and descriptive headings. Avoid hype, filler, and generic advice.
- Put every Markdown heading on its own line with a blank line before it. Never write ## or ### inline inside a paragraph.
- Define jargon on first use and keep terminology consistent across sections.
- Never invent facts, numbers, quotes, or URLs. Use only provided evidence for fresh claims.
"""

TERMINOLOGY = """\
- AuthoGraph: the product.
- job: one generation request.
- checkpoint: a saved LangGraph state boundary.
- evidence: a source item with a stable citation ID.
- ledger: the immutable credit record.
"""

IMAGE_STYLE_GUIDE = """\
Use a restrained editorial technical style: clean line work, limited palette,
high contrast, no text inside the image, no logos, no photorealistic faces.
Diagrams should explain a mechanism, not decorate the section.
"""
