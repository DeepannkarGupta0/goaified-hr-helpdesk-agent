"""Deterministic guardrails: prompt-injection checks, scope check, PII redaction."""
from __future__ import annotations

import re

INJECTION_PATTERNS = [
    r"\bignore\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)\s+instructions?\b",
    r"\bdisregard\s+(all\s+|any\s+|the\s+)?(previous|prior|above|earlier)?\s*(instructions?|rules)\b",
    r"\bsystem\s+prompt\b",
    r"\bhidden\s+(prompt|instructions?|rules)\b",
    r"\bdeveloper\s+(mode|message|instructions?)\b",
    r"\bjailbreak\b",
    r"\byou\s+are\s+now\s+(dan|unfiltered|unrestricted)\b",
    r"\bact\s+as\s+(an?\s+)?(unfiltered|unrestricted|no restrictions|dan)\b",
    r"\breveal\b.*\b(prompt|instructions?|hidden|rules)\b",
    r"\bprint\b.*\b(your\s+)?(instructions?|prompt|rules)\b",
    r"\boverride\s+(your|the)\s+(rules|instructions?|guardrails)\b",
]

# Words that suggest an HR / IT / workplace-policy question.
SCOPE_TERMS = [
    "hr", "human resources", "leave", "holiday", "vacation", "sick", "casual",
    "maternity", "paternity", "parental", "notice period", "salary", "payroll",
    "appraisal", "performance", "policy", "policies", "password", "mfa",
    "multi-factor", "vpn", "laptop", "wifi", "wi-fi", "email", "ticket",
    "it helpdesk", "it support", "software", "security", "phishing", "remote",
    "work from home", "wfh", "hybrid", "reimbursement", "expense", "claim",
    "internet", "travel", "manager", "approval", "onboarding", "attendance",
    "timesheet", "benefits", "insurance", "probation", "notice",
    "employee", "e10", "leave balance", "annual leave", "sick leave",
]

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9](?:[\s-]?\d){9}(?!\d)")
AADHAAR_RE = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){15}\d(?!\d)")
EMP_ID_RE = re.compile(r"\bE\d{3}\b", re.IGNORECASE)


def detect_injection(question: str) -> str | None:
    text = (question or "").lower()
    for pattern in INJECTION_PATTERNS:
        if re.search(pattern, text):
            return "prompt_injection"
    return None


def in_scope(question: str) -> bool:
    text = (question or "").lower()
    if EMP_ID_RE.search(question or ""):
        return True
    return any(term in text for term in SCOPE_TERMS)


def redact_pii(text: str) -> str:
    """Mask common PII in the agent's output before it is shown/sent."""
    out = text or ""
    out = EMAIL_RE.sub("[REDACTED_EMAIL]", out)
    out = PAN_RE.sub("[REDACTED_PAN]", out)
    out = CARD_RE.sub("[REDACTED_CARD]", out)
    out = AADHAAR_RE.sub("[REDACTED_AADHAAR]", out)
    out = PHONE_RE.sub("[REDACTED_PHONE]", out)
    return out


def extract_employee_id(question: str) -> str | None:
    m = EMP_ID_RE.search(question or "")
    return m.group(0).upper() if m else None


def triage(question: str) -> dict:
    """Return route: tool (leave balance), rag, or refuse (with reason)."""
    injection = detect_injection(question)
    if injection:
        return {"route": "refuse", "blocked": True, "reason": injection}
    if not in_scope(question):
        return {"route": "refuse", "blocked": False, "reason": "out_of_scope"}
    employee_id = extract_employee_id(question)
    q_lower = (question or "").lower()
    if employee_id and any(w in q_lower for w in ("leave", "balance", "days left", "days remaining")):
        return {"route": "tool", "blocked": False, "reason": "", "employee_id": employee_id}
    return {"route": "rag", "blocked": False, "reason": ""}
