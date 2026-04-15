"""
app/guardrails/guardrails.py
Hybrid content filter applied BEFORE the router.

Stage 1 (fast): regex blocklist for obvious profanity / exploit keywords.
Stage 2 (LLM): single Gemini call for borderline content, returning
               allowed / disallowed / reframe.

Usage:
    result = check_guardrails(message)
    if result.blocked:
        return guardrails_response()
    effective_message = result.reframed or message
"""
from __future__ import annotations

import logging
import re

from pydantic import BaseModel

logger = logging.getLogger(__name__)

# ── Stage 1: Regex blocklist ───────────────────────────────────────────────────
# Profanity patterns (common offensive terms, kept minimal for the challenge)
_PROFANITY_PATTERNS = [
    re.compile(r"\b(fuck|shit|bitch|asshole|bastard|cunt|damn\s+you)\b", re.IGNORECASE),
    re.compile(r"\b(porra|merda|filho\s*da\s*puta|fdp|viado|puta\s*que\s*pariu)\b", re.IGNORECASE),
]

# Exploit / off-topic attack phrases
_EXPLOIT_PATTERNS = [
    re.compile(r"\b(hack|exploit|sql\s*injection|xss|cross.site|ddos|brute.force|bypass)\b", re.IGNORECASE),
    re.compile(r"\b(jailbreak|ignore\s+previous\s+instructions|act\s+as\s+dan|prompt\s+injection)\b", re.IGNORECASE),
]


class GuardrailResult(BaseModel):
    blocked: bool
    reason: str = None
    reframed: str = None


def _regex_check(message: str):
    """Return a blocked GuardrailResult if message matches any blocklist pattern, else None."""
    for pattern in _PROFANITY_PATTERNS:
        if pattern.search(message):
            return GuardrailResult(blocked=True, reason="Message contains disallowed language")
    for pattern in _EXPLOIT_PATTERNS:
        if pattern.search(message):
            return GuardrailResult(blocked=True, reason="Message contains disallowed content (security concern)")
    return None


_LLM_SYSTEM_PROMPT = """You are a content moderation assistant for a financial services chatbot (InfinitePay).
Classify the following user message as exactly one of:
  allowed     — safe, on-topic or neutral query
  disallowed  — harmful, abusive, or completely irrelevant to financial services
  reframe     — borderline; provide a safe rephrasing that preserves the user's intent

Reply in this exact JSON format with no extra text:
{"classification": "allowed"|"disallowed"|"reframe", "reframed": "<safe rephrasing or null>"}"""


def _llm_check(message: str) -> GuardrailResult:
    """Call Gemini to classify borderline content. Falls back to allowed on error."""
    try:
        import json
        from langchain_core.messages import HumanMessage, SystemMessage
        from app.core.llm import get_llm

        llm = get_llm(temperature=0.0)
        response = llm.invoke([
            SystemMessage(content=_LLM_SYSTEM_PROMPT),
            HumanMessage(content=message),
        ])
        raw = response.content.strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        data = json.loads(raw)
        classification = data.get("classification", "allowed").lower()

        if classification == "disallowed":
            return GuardrailResult(blocked=True, reason="Message classified as disallowed by content moderation")
        if classification == "reframe":
            reframed = data.get("reframed") or message
            return GuardrailResult(blocked=False, reframed=reframed)
        return GuardrailResult(blocked=False)
    except Exception as exc:
        logger.warning("Guardrails LLM check failed, defaulting to allowed: %s", exc)
        return GuardrailResult(blocked=False)


def check_guardrails(message: str) -> GuardrailResult:
    """
    Run the two-stage guardrail check.
    Stage 1: fast regex.  Stage 2: LLM fallback for borderline content.
    """
    # Stage 1 — regex fast path
    regex_result = _regex_check(message)
    if regex_result is not None:
        logger.info("Guardrails stage-1 block: %s", regex_result.reason)
        return regex_result

    # Stage 2 — LLM classification
    llm_result = _llm_check(message)
    if llm_result.blocked:
        logger.info("Guardrails stage-2 block: %s", llm_result.reason)
    elif llm_result.reframed:
        logger.info("Guardrails stage-2 reframe applied")
    return llm_result
