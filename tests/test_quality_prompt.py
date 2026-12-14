import os
import sys

os.environ.setdefault("ANTHROPIC_API_KEY", "test-key")
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from generate import build_session_quality_prompt  # noqa: E402


def _session(**kw):
    s = {"name": "Alex", "session_notes": "Worked on fractions.", "pages": 5, "goal": 8,
         "lp_assigned": False, "assessment": "", "schoolwork_description": ""}
    s.update(kw)
    return s


def _prompt(*sessions):
    return build_session_quality_prompt({"sessions": list(sessions)})


def test_missing_lp_is_still_shown_to_the_ai():
    assert "LP assigned: NO - MISSING" in _prompt(_session())
    assert "LP assigned: yes" in _prompt(_session(lp_assigned=True))


def test_assessment_and_schoolwork_context_is_included_per_session():
    p = _prompt(_session(assessment="Pre-Assessment", schoolwork_description="Chapter 4 test review"))
    assert "Assessment: Pre-Assessment" in p
    assert "Schoolwork: Chapter 4 test review" in p


def test_blank_assessment_and_schoolwork_show_none():
    p = _prompt(_session())
    assert "Assessment: none" in p
    assert "Schoolwork: none" in p


def test_prompt_says_not_to_call_out_missing_lp_for_assessment_or_homework():
    p = _prompt(_session()).lower()
    assert "do not mention a missing learning plan" in p
    assert "assessment" in p and "homework" in p
    assert "neither" in p
