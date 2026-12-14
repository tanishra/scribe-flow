"""Editor pass: structure, transitions, budgets, duplication, and citations."""

from __future__ import annotations

from typing import Awaitable, Callable

from langchain_core.messages import HumanMessage, SystemMessage

from ..domain.llm_roles import llm_role
from ..ports.events import emit_event
from ..ports.llm import LLM
from ..prompts.style import STYLE_GUIDE, TERMINOLOGY
from ..prompts.templates import EDITOR_SYSTEM
from ..schemas.node_io import EditorInput, EditorOutput
from ..schemas.quality import (
    CitationClaim,
    CitationReport,
    ClaimAuditResult,
    QualityIssue,
    QualityReport,
    SectionRepairResult,
)
from ..services.citation_service import CitationRegistry, check_url_liveness
from ..services.logging_service import logger
from ..services.moderation_service import detect_pii
from ..services.quality_service import (
    append_missing_bullets,
    budget_bounds,
    citation_claim_stub,
    citation_coverage,
    count_words,
    duplication_score,
    evaluate_section,
    flesch_reading_ease,
    merge_sections,
    missing_structure,
    originality_overlap,
    remove_duplicate_sentences,
    tone_check,
    trim_to_word_budget,
)
from ..settings import Settings, get_settings

UrlChecker = Callable[[str, float], Awaitable[bool]]


class EditorNode:
    def __init__(
        self,
        llm: LLM,
        *,
        settings: Settings | None = None,
        url_checker: UrlChecker | None = None,
    ) -> None:
        self.llm = llm
        self.settings = settings or get_settings()
        self.url_checker = url_checker

    async def __call__(self, state: dict) -> dict:
        data = EditorInput.model_validate(state)
        await emit_event(
            "stage_started",
            {
                "stage": "editing",
                "message": "Editor is harmonizing voice, transitions, budgets, and citations...",
            },
        )
        task_map = {task.id: task for task in data.plan.tasks}
        edited: list[tuple[int, str]] = []
        section_quality = []
        issues: list[QualityIssue] = []
        attempts = 0

        for _index, (task_id, content) in enumerate(data.sections):
            task = task_map.get(task_id)
            if task is None:
                edited.append((task_id, content))
                continue

            previous = edited[-1][1] if edited else ""
            previous_ending = previous[-400:].strip()
            next_goal = ""
            order = sorted(task_map)
            position = order.index(task_id) if task_id in order else -1
            if 0 <= position < len(order) - 1:
                next_goal = task_map[order[position + 1]].goal

            section = content
            quality = evaluate_section(
                task,
                section,
                tolerance=self.settings.editor_word_tolerance,
            )
            for _attempt in range(self.settings.editor_max_repairs):
                if quality.within_budget and not quality.missing_bullets:
                    break
                repaired = await self._repair_section(
                    task,
                    section,
                    previous_ending=previous_ending,
                    next_goal=next_goal,
                    missing_bullets=quality.missing_bullets,
                )
                attempts += 1
                if not repaired or repaired == section:
                    break
                section = repaired
                quality = evaluate_section(
                    task,
                    section,
                    tolerance=self.settings.editor_word_tolerance,
                )

            if quality.missing_bullets:
                section = append_missing_bullets(section, quality.missing_bullets)
                issues.append(
                    QualityIssue(
                        code="bullets_appended",
                        message="Missing bullets were appended to the section.",
                        task_id=task.id,
                    )
                )
            bounds = budget_bounds(
                task.target_words,
                self.settings.editor_word_tolerance,
            )
            if count_words(section) > bounds.maximum:
                section = trim_to_word_budget(section, bounds.maximum)
                issues.append(
                    QualityIssue(
                        code="word_budget_trimmed",
                        message="Section was trimmed to the word budget.",
                        task_id=task.id,
                    )
                )
            quality = evaluate_section(
                task,
                section,
                tolerance=self.settings.editor_word_tolerance,
            )
            if not quality.within_budget:
                issues.append(
                    QualityIssue(
                        code="word_budget_missed",
                        message=(
                            f"Section has {quality.word_count} words; budget is "
                            f"{quality.min_words}-{quality.max_words}."
                        ),
                        task_id=task.id,
                    )
                )
            if task.requires_citation and not quality.has_citation:
                issues.append(
                    QualityIssue(
                        code="missing_citation",
                        message="Section requires a citation but contains no evidence ID.",
                        task_id=task.id,
                    )
                )
            section_quality.append(quality)
            edited.append((task_id, section))

        edited = remove_duplicate_sentences(edited)
        merged = merge_sections(data.plan, edited)
        registry = CitationRegistry.build(data.evidence)
        citation = await self._audit_citations(
            merged,
            registry,
            mode=data.mode,
        )
        for claim in citation.unsupported:
            issues.append(
                QualityIssue(
                    code="unsupported_claim",
                    message=claim[:300],
                )
            )
        duplication = duplication_score([content for _, content in edited])
        source_text = registry.format_for_prompt()
        originality = originality_overlap(merged, source_text)
        if originality > self.settings.originality_threshold:
            issues.append(
                QualityIssue(
                    code="originality",
                    message=(
                        f"Article overlap with sources is {originality:.0%}; "
                        f"threshold is {self.settings.originality_threshold:.0%}."
                    ),
                )
            )
        if duplication > self.settings.quality_duplication_threshold:
            issues.append(
                QualityIssue(
                    code="duplication",
                    message=(
                        f"Cross-section duplication is {duplication:.0%}; "
                        f"threshold is {self.settings.quality_duplication_threshold:.0%}."
                    ),
                )
            )

        structure = missing_structure(data.plan)
        for section_type in structure:
            issues.append(
                QualityIssue(
                    code="missing_structure",
                    message=f"Plan is missing a {section_type} section.",
                )
            )

        _tone_ok, tone_issues = tone_check(data.plan.tone, merged)
        issues.extend(tone_issues)
        pii_findings = detect_pii(merged)
        for finding in pii_findings:
            issues.append(
                QualityIssue(
                    code="pii_detected",
                    message=f"Detected {finding} in the article.",
                )
            )
        quality = QualityReport(
            mode=data.mode,
            sections=section_quality,
            duplication=duplication,
            duplication_threshold=self.settings.quality_duplication_threshold,
            missing_structure=structure,
            citation=citation,
            citation_coverage_target=self.settings.citation_coverage_target,
            reading_ease=flesch_reading_ease(merged),
            originality=originality,
            originality_threshold=self.settings.originality_threshold,
            tone=data.plan.tone,
            pii_findings=pii_findings,
            issues=issues,
            editor_attempts=attempts,
        )
        await emit_event(
            "quality_ready",
            {
                "duplication": quality.duplication,
                "citation_coverage": quality.citation.coverage,
                "issues": len(quality.issues),
            },
        )
        output = EditorOutput(
            sections=edited,
            edited_md=merged,
            quality=quality.model_dump(),
        )
        return {
            "sections": output.sections,
            "edited_md": output.edited_md,
            "quality": output.quality,
        }

    async def _repair_section(
        self,
        task,
        content: str,
        *,
        previous_ending: str,
        next_goal: str,
        missing_bullets: list[str],
    ) -> str:
        prompt = (
            f"Blog section type: {task.section_type}\n"
            f"Section title: {task.title}\n"
            f"Goal: {task.goal}\n"
            f"Target words: {task.target_words}\n"
            f"Requires citation: {task.requires_citation}\n"
            f"Missing bullets: {missing_bullets}\n"
            f"Previous section ending:\n{previous_ending or '(none)'}\n"
            f"Next section goal:\n{next_goal or '(none)'}\n"
            f"Style guide:\n{STYLE_GUIDE}\n"
            f"Terminology:\n{TERMINOLOGY}\n"
            f"Current section:\n{content}\n"
            "Return the repaired section only. Do not invent evidence IDs."
        )
        try:
            structured = self.llm.with_structured_output(SectionRepairResult)
            with llm_role("editor"):
                result = await structured.ainvoke(
                    [
                        SystemMessage(content=EDITOR_SYSTEM),
                        HumanMessage(content=prompt),
                    ]
                )
            return result.content.strip()
        except Exception as exc:
            logger.warning("Section repair failed for task %s: %s", task.id, exc)
            return ""

    async def _audit_citations(
        self,
        content: str,
        registry: CitationRegistry,
        *,
        mode: str,
    ) -> CitationReport:
        claims: list[CitationClaim] = []
        try:
            structured = self.llm.with_structured_output(ClaimAuditResult)
            with llm_role("judge"):
                result = await structured.ainvoke(
                    [
                        SystemMessage(
                            content=(
                                "Extract factual claims from the article. For each "
                                "claim, list the evidence IDs that support it. A claim "
                                "with no evidence ID is unsupported. Do not invent IDs."
                            )
                        ),
                        HumanMessage(
                            content=(
                                f"Evidence registry:\n{registry.format_for_prompt()}\n\n"
                                f"Article:\n{content}"
                            )
                        ),
                    ]
                )
            claims = result.claims
        except Exception as exc:
            logger.warning("Citation judge failed; using deterministic fallback: %s", exc)
            claims = [
                CitationClaim(claim=claim, evidence_ids=ids, supported=supported)
                for claim, ids, supported in citation_claim_stub(
                    content,
                    registry.ids(),
                )
            ]

        valid_ids = registry.ids()
        cited_urls: dict[str, str] = {}
        for claim in claims:
            valid = bool(claim.evidence_ids) and all(
                identifier in valid_ids for identifier in claim.evidence_ids
            )
            if not claim.evidence_ids and mode != "closed_book":
                valid = False
            if mode == "closed_book" and not claim.evidence_ids:
                valid = True
            claim.supported = bool(claim.supported and valid) or (mode == "closed_book" and valid)
            if claim.supported:
                for identifier in claim.evidence_ids:
                    item = registry.get(identifier)
                    if item:
                        cited_urls[identifier] = item.url

        live_urls: dict[str, bool] = {}
        if self.settings.enable_url_liveness_check and cited_urls and self.url_checker:
            live_urls = await check_url_liveness(
                cited_urls.values(),
                checker=self.url_checker,
                timeout=self.settings.url_check_timeout_seconds,
            )

        unsupported = [claim.claim for claim in claims if not claim.supported]
        if live_urls:
            for identifier, url in cited_urls.items():
                if live_urls.get(url) is False:
                    for claim in claims:
                        if identifier in claim.evidence_ids and claim.claim not in unsupported:
                            unsupported.append(claim.claim)
                            claim.supported = False

        coverage = citation_coverage(
            [(claim.claim, claim.evidence_ids, claim.supported) for claim in claims]
        )
        if mode == "closed_book":
            coverage = 1.0
            unsupported = []
        return CitationReport(
            claims=claims,
            coverage=coverage,
            unsupported=unsupported,
            live_urls=live_urls,
            checked_urls=len(live_urls),
        )
