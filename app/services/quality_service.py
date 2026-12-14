"""Deterministic content-quality checks and repairs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

from ..schemas.models import Plan, Task
from ..schemas.quality import QualityIssue, SectionQuality

_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_CITATION_RE = re.compile(r"\[(E[0-9a-f]{6,})\]")


@dataclass(frozen=True)
class BudgetBounds:
    minimum: int
    maximum: int


def count_words(text: str) -> int:
    return len(_WORD_RE.findall(text or ""))


def budget_bounds(target_words: int, tolerance: float = 0.15) -> BudgetBounds:
    return BudgetBounds(
        minimum=max(1, round(target_words * (1 - tolerance))),
        maximum=round(target_words * (1 + tolerance)),
    )


def _tokens(text: str) -> set[str]:
    return {
        word.lower()
        for word in _WORD_RE.findall(text or "")
        if len(word) >= 4
    }


def bullet_coverage(section: str, bullets: Iterable[str]) -> list[str]:
    section_tokens = _tokens(section)
    missing: list[str] = []
    for bullet in bullets:
        bullet_tokens = _tokens(bullet)
        if not bullet_tokens:
            continue
        matched = len(bullet_tokens & section_tokens)
        if matched / len(bullet_tokens) < 0.5:
            missing.append(bullet)
    return missing


def evaluate_section(
    task: Task,
    content: str,
    *,
    tolerance: float = 0.15,
) -> SectionQuality:
    bounds = budget_bounds(task.target_words, tolerance)
    words = count_words(content)
    return SectionQuality(
        task_id=task.id,
        title=task.title,
        section_type=task.section_type,
        word_count=words,
        target_words=task.target_words,
        min_words=bounds.minimum,
        max_words=bounds.maximum,
        within_budget=bounds.minimum <= words <= bounds.maximum,
        missing_bullets=bullet_coverage(content, task.bullets),
        requires_citation=task.requires_citation,
        has_citation=bool(_CITATION_RE.search(content)),
        reading_ease=flesch_reading_ease(content),
    )


def trim_to_word_budget(text: str, maximum: int) -> str:
    if count_words(text) <= maximum:
        return text
    sentences = [sentence for sentence in _SENTENCE_RE.split(text) if sentence.strip()]
    kept: list[str] = []
    for sentence in sentences:
        candidate = " ".join([*kept, sentence]).strip()
        if count_words(candidate) > maximum and kept:
            break
        kept.append(sentence.strip())
    trimmed = " ".join(kept).strip()
    if count_words(trimmed) > maximum:
        trimmed = " ".join(_WORD_RE.findall(trimmed)[:maximum])
    return trimmed


def append_missing_bullets(content: str, missing: list[str]) -> str:
    if not missing:
        return content
    return content.rstrip() + "\n\n" + "\n".join(f"- {item}" for item in missing)


def _sentence_keys(sections: Iterable[str]) -> list[list[str]]:
    result: list[list[str]] = []
    for section in sections:
        keys: list[str] = []
        for sentence in _SENTENCE_RE.split(section or ""):
            normalized = " ".join(_WORD_RE.findall(sentence.lower()))
            if len(normalized.split()) >= 8:
                keys.append(normalized)
        result.append(keys)
    return result


def duplication_score(sections: Iterable[str]) -> float:
    keys = _sentence_keys(sections)
    seen: set[str] = set()
    total = 0
    duplicates = 0
    for section in keys:
        for key in section:
            total += 1
            if key in seen:
                duplicates += 1
            seen.add(key)
    return duplicates / total if total else 0.0


def remove_duplicate_sentences(
    sections: list[tuple[int, str]],
) -> list[tuple[int, str]]:
    seen: set[str] = set()
    result: list[tuple[int, str]] = []
    for task_id, section in sections:
        kept: list[str] = []
        for sentence in _SENTENCE_RE.split(section or ""):
            normalized = " ".join(_WORD_RE.findall(sentence.lower()))
            key = normalized if len(normalized.split()) >= 8 else ""
            if key and key in seen:
                continue
            kept.append(sentence.strip())
            if key:
                seen.add(key)
        cleaned = " ".join(item for item in kept if item).strip()
        result.append((task_id, cleaned or section))
    return result


def missing_structure(plan: Plan) -> list[str]:
    present = {task.section_type for task in plan.tasks}
    return [
        section_type
        for section_type in ("introduction", "conclusion")
        if section_type not in present
    ]


def merge_sections(
    plan: Plan,
    sections: list[tuple[int, str]],
) -> str:
    ordered = [content for _, content in sorted(sections, key=lambda item: item[0])]
    body = "\n\n".join(ordered).strip()
    return f"# {plan.blog_title}\n\n{body}\n"


def citation_ids(text: str) -> list[str]:
    return _CITATION_RE.findall(text or "")


def _shingles(text: str, size: int = 8) -> set[str]:
    words = [word.lower() for word in _WORD_RE.findall(text or "")]
    return {
        " ".join(words[index : index + size])
        for index in range(0, max(0, len(words) - size + 1))
    }


def originality_overlap(article: str, sources: str) -> float:
    article_shingles = _shingles(article)
    if not article_shingles:
        return 0.0
    source_shingles = _shingles(sources)
    return len(article_shingles & source_shingles) / len(article_shingles)


def citation_coverage(claims: list[tuple[str, list[str], bool]]) -> float:
    if not claims:
        return 1.0
    supported = sum(1 for _, _, is_supported in claims if is_supported)
    return supported / len(claims)


def flesch_reading_ease(text: str) -> float:
    words = _WORD_RE.findall(text or "")
    if not words:
        return 0.0
    sentences = max(1, len([s for s in _SENTENCE_RE.split(text) if s.strip()]))
    syllables = sum(_syllables(word) for word in words)
    return round(
        206.835
        - 1.015 * (len(words) / sentences)
        - 84.6 * (syllables / len(words)),
        1,
    )


def _syllables(word: str) -> int:
    word = word.lower()
    vowels = "aeiouy"
    count = 0
    previous_was_vowel = False
    for character in word:
        is_vowel = character in vowels
        if is_vowel and not previous_was_vowel:
            count += 1
        previous_was_vowel = is_vowel
    if word.endswith("e") and count > 1:
        count -= 1
    return max(1, count)


def tone_check(tone: str, text: str) -> tuple[bool, list[QualityIssue]]:
    """Lightweight tone heuristic; the editor handles nuance."""
    issues: list[QualityIssue] = []
    if not text.strip():
        issues.append(
            QualityIssue(
                code="empty",
                message="The edited article is empty.",
            )
        )
    if len(text) > 0 and text.count("!") > max(3, len(text) // 4000):
        issues.append(
            QualityIssue(
                code="tone_exclamation",
                message="Too many exclamation marks for a professional article.",
            )
        )
    return not issues, issues


def citation_claim_stub(text: str, registry_ids: set[str]) -> list[tuple[str, list[str], bool]]:
    """Deterministic fallback when the citation judge is unavailable."""
    claims: list[tuple[str, list[str], bool]] = []
    for sentence in _SENTENCE_RE.split(text or ""):
        ids = citation_ids(sentence)
        if ids:
            claims.append((sentence.strip(), ids, all(i in registry_ids for i in ids)))
    return claims


def build_article_schema(
    *,
    title: str,
    description: str,
    slug: str,
    keywords: str,
    canonical_url: str,
    author: str = "AuthoGraph AI",
) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": title,
        "description": description,
        "keywords": [item.strip() for item in keywords.split(",") if item.strip()],
        "url": canonical_url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonical_url},
        "author": {"@type": "Organization", "name": author},
        "publisher": {"@type": "Organization", "name": "AuthoGraph AI"},
        "inLanguage": "en",
        "identifier": slug,
    }
