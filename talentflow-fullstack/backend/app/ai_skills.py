"""Optional AI skill inference with Claude.

Reads a resume's work history and returns skills from the company's skill catalog that
the person evidently has, including ones implied by what they built rather than listed.
Off unless AI_SKILL_INFERENCE=true; resume text is then sent to the Anthropic API.
Any failure falls back to the rule-based extraction, so resume analysis never depends on it.
"""

import logging

from pydantic import BaseModel, Field

from app import skills_taxonomy as taxonomy
from app.core.config import settings

logger = logging.getLogger(__name__)

MAX_RESUME_CHARS = 200_000

SYSTEM_PROMPT = """You analyse resumes for an internal job marketplace. You are given a resume and the company's skill catalog.
Return the catalog skills the person demonstrably has. Include skills that are clearly implied by the work they describe,
for example someone who "migrated services to EKS and wrote Helm charts" has Kubernetes and Docker even if neither word appears.
Only use names exactly as written in the catalog. Do not include a skill on weak evidence such as a single buzzword with no
related work, a course they merely plan to take, or technology used by colleagues rather than the person.
For each skill give a short evidence quote or paraphrase from the resume.
Also estimate total years of professional experience from the dates in the work history, or null when dates are missing."""


class InferredSkill(BaseModel):
    skill: str = Field(description="Exact skill name from the catalog")
    evidence: str = Field(description="Short quote or paraphrase from the resume that shows the skill")


class ResumeAnalysis(BaseModel):
    skills: list[InferredSkill]
    years_experience: float | None = Field(description="Total years of professional experience, or null if unclear")


class Inference(BaseModel):
    skills: dict[str, str]  # catalog name -> evidence
    years_experience: float | None


def enabled() -> bool:
    return settings.ai_skill_inference


def infer(resume_text: str, catalog: list[str]) -> Inference | None:
    """Return catalog skills inferred from the resume, or None when inference is off or fails."""
    if not enabled() or not catalog or not resume_text.strip():
        return None
    if len(resume_text) > MAX_RESUME_CHARS:
        logger.warning("Resume has %s characters; skipping AI inference rather than truncating it", len(resume_text))
        return None
    try:
        import anthropic

        client = anthropic.Anthropic()
        response = client.beta.messages.parse(
            model=settings.ai_model,
            max_tokens=16000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": settings.ai_effort},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": "Skill catalog:\n" + "\n".join(f"- {name}" for name in sorted(catalog))
                       + f"\n\nResume:\n<resume>\n{resume_text}\n</resume>"}],
            output_format=ResumeAnalysis,
        )
    except anthropic.APIConnectionError:
        logger.warning("AI skill inference unavailable (connection error); using rule-based extraction")
        return None
    except anthropic.APIStatusError as error:
        logger.warning("AI skill inference failed with HTTP %s; using rule-based extraction", error.status_code)
        return None
    except Exception:
        logger.exception("AI skill inference failed; using rule-based extraction")
        return None
    if response.stop_reason == "refusal" or response.parsed_output is None:
        logger.warning("AI skill inference returned no usable result (stop_reason=%s)", response.stop_reason)
        return None
    by_key = {taxonomy.canonical(name): name for name in catalog}
    skills: dict[str, str] = {}
    for item in response.parsed_output.skills:
        name = by_key.get(taxonomy.canonical(item.skill))
        if name:  # Ignore anything outside the catalog.
            skills.setdefault(name, item.evidence[:300])
    years = response.parsed_output.years_experience
    return Inference(skills=skills, years_experience=years if years is not None and 0 <= years <= 60 else None)
