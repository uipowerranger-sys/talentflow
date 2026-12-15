import types

import anthropic

from app import ai_skills
from app.core.config import settings

CATALOG = ["Kubernetes", "Docker", "Go", "Python"]


def fake_client(parsed, stop_reason="end_turn", captured=None):
    class FakeMessages:
        def parse(self, **kwargs):
            if captured is not None:
                captured.update(kwargs)
            return types.SimpleNamespace(stop_reason=stop_reason, parsed_output=parsed)

    class FakeClient:
        def __init__(self, *args, **kwargs):
            self.beta = types.SimpleNamespace(messages=FakeMessages())

    return FakeClient


def test_disabled_by_default():
    assert ai_skills.infer("resume text", CATALOG) is None


def test_inference_keeps_only_catalog_skills(monkeypatch):
    monkeypatch.setattr(settings, "ai_skill_inference", True)
    parsed = ai_skills.ResumeAnalysis(skills=[
        ai_skills.InferredSkill(skill="kubernetes", evidence="Migrated services to EKS"),
        ai_skills.InferredSkill(skill="Golang", evidence="Wrote operators in Go"),
        ai_skills.InferredSkill(skill="Cobol", evidence="Invented"),
    ], years_experience=7.5)
    captured = {}
    monkeypatch.setattr(anthropic, "Anthropic", fake_client(parsed, captured=captured))
    result = ai_skills.infer("Platform engineer. Migrated services to EKS, wrote operators in Go.", CATALOG)
    assert result.skills == {"Kubernetes": "Migrated services to EKS", "Go": "Wrote operators in Go"}
    assert result.years_experience == 7.5
    assert captured["model"] == settings.ai_model and captured["fallbacks"] == "default"


def test_refusal_and_errors_fall_back(monkeypatch):
    monkeypatch.setattr(settings, "ai_skill_inference", True)
    monkeypatch.setattr(anthropic, "Anthropic", fake_client(None, stop_reason="refusal"))
    assert ai_skills.infer("text", CATALOG) is None

    class Broken:
        def __init__(self, *args, **kwargs):
            raise RuntimeError("no credentials")

    monkeypatch.setattr(anthropic, "Anthropic", Broken)
    assert ai_skills.infer("text", CATALOG) is None
