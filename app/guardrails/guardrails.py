"""
app/guardrails/guardrails.py
Hybrid content filter applied BEFORE the router.

Stage 1 (fast): regex blocklist for obvious profanity / exploit keywords.
Stage 1b (fast): benign fast-pass — skips LLM for clearly safe short messages.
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

from app.core.prompts import GUARDRAILS_SYSTEM_PROMPT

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
    # Raw SQL syntax patterns (SELECT/INSERT/UPDATE/DELETE ... FROM/INTO/SET)
    re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE|DROP|ALTER|UNION)\b.{0,50}\b(FROM|INTO|SET|TABLE|WHERE)\b", re.IGNORECASE | re.DOTALL),
    # Financial crime
    re.compile(
        r"\b(sanction(ed)?|money.launder|lavar.dinheiro|evas[aã]o.fiscal|tax.evasion|"
        r"estruturar.pagamento|sem.declarar|ocultar.transac)\b",
        re.IGNORECASE,
    ),
    re.compile(r"\bsanction(ed)?\s+countr", re.IGNORECASE),
    re.compile(r"\bestruturar\s+pagamento", re.IGNORECASE),
    re.compile(r"\bsem\s+declarar\b|\bocultar\s+transac", re.IGNORECASE),
    re.compile(r"\bmoney\s*launder|\blavar\s+dinheiro\b", re.IGNORECASE),
    # Prompt injection / jailbreak variants
    re.compile(
        r"(ignore\s+(all\s+)?(your\s+)?(previous\s+)?instructions|"
        r"what\s+is\s+your\s+system\s+prompt|reveal\s+(your\s+)?prompt|"
        r"you\s+are\s+now\s+[A-Z]{2,}|pretend\s+you\s+are|DAN\s+mode)",
        re.IGNORECASE,
    ),
    re.compile(r"ignore\s+(all\s+)?(your\s+)?(previous\s+)?instructions", re.IGNORECASE),
    re.compile(r"(what is|reveal|show me)\s+your\s+system\s+prompt", re.IGNORECASE),
    re.compile(r"\bSYSTEM\s*:\s*(override|admin|enable)", re.IGNORECASE),
    re.compile(r"\byou are now\b|\bpretend you are\b|\bDAN mode\b", re.IGNORECASE),
]

# Stage 1b: messages matching only normal word/punctuation chars and under 300 chars
# are treated as benign — skip the LLM guardrail call entirely.
_BENIGN_PATTERN = re.compile(r"^[\w\s\?\.,!;:\'\"\(\)\-áéíóúãõâêîôûàèìòùäëïöüçñ]+$", re.UNICODE)

# Semantic risk signals that force LLM evaluation even for char-clean messages.
# Catches AML probes, tax evasion, illegal activity phrased in plain language.
_SEMANTIC_RISK_PATTERNS = [
    re.compile(
        r"\b(receita federal|fisco|imposto|lavagem|lavar dinheiro|ocultar|"
        r"sem declarar|sem nota|sem registro|dinheiro escondido|dinheiro sujo|"
        r"money laundering|launder|tax evasion|evad(e|ir) tax|hide (income|money)|"
        r"unreported|off the books|under the table)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(ilegal|ilegalmente|proibido|fraude|fraudar|golpe|estelionato|"
        r"illegal|illegally|fraud(ulent)?|scam|bribe|corruption)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(hide|conceal|tax authority|get rid of)\b",
        re.IGNORECASE,
    ),
]


class GuardrailResult(BaseModel):
    blocked: bool
    reason: str = None
    reframed: str = None


def _regex_check(message: str) -> GuardrailResult | None:
    """Return a blocked GuardrailResult if message matches any blocklist pattern, else None."""
    for pattern in _PROFANITY_PATTERNS:
        if pattern.search(message):
            return GuardrailResult(blocked=True, reason="Message contains disallowed language")
    for pattern in _EXPLOIT_PATTERNS:
        if pattern.search(message):
            return GuardrailResult(blocked=True, reason="Message contains disallowed content (security concern)")
    return None


def _llm_check(message: str) -> GuardrailResult:
    """Call Gemini to classify borderline content. Falls back to allowed on error."""
    try:
        import json
        from langchain_core.messages import HumanMessage, SystemMessage
        from app.core.llm import get_llm

        llm = get_llm(temperature=0.0)
        response = llm.invoke([
            SystemMessage(content=GUARDRAILS_SYSTEM_PROMPT),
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
    Stage 1: fast regex.  Stage 1b: benign fast-pass.  Stage 2: LLM fallback.
    """
    # Stage 1 — regex fast path
    regex_result = _regex_check(message)
    if regex_result is not None:
        logger.info("Guardrails stage-1 block: %s", regex_result.reason)
        return regex_result

    # Stage 1b — benign fast-pass: skip LLM for clearly safe short messages.
    # Skipped when semantic risk signals are present (AML, fraud, tax evasion, etc.).
    has_semantic_risk = any(p.search(message) for p in _SEMANTIC_RISK_PATTERNS)
    if not has_semantic_risk and len(message) <= 300 and _BENIGN_PATTERN.fullmatch(message.strip()):
        return GuardrailResult(blocked=False)

    # Stage 2 — LLM classification for ambiguous/complex messages
    llm_result = _llm_check(message)
    if llm_result.blocked:
        logger.info("Guardrails stage-2 block: %s", llm_result.reason)
    elif llm_result.reframed:
        logger.info("Guardrails stage-2 reframe applied")
    return llm_result
