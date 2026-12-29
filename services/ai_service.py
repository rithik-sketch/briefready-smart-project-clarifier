from __future__ import annotations

import json
import os
import re
from typing import Any, Optional

from google import genai
from google.genai import types

MAX_REQUEST_CHARS = 8000

SAMPLE_REQUESTS: list[dict[str, str]] = [
    {
        "title": "Modern Shopping Website",
        "request": "Build a modern shopping website as soon as possible with payment facilities.",
    },
    {
        "title": "Clinic Appointment Portal",
        "request": (
            "We need a clean patient booking portal for our 3-doctor clinic. Patients should be able "
            "to book appointments online, receive reminders, and view doctor availability. "
            "Launch target is next month."
        ),
    },
    {
        "title": "SaaS Analytics Dashboard",
        "request": (
            "Create a fast, mobile-friendly analytics dashboard for our B2B customers with user login, "
            "CSV export, and role-based access. Budget is tight so keep it simple."
        ),
    },
]


def get_gemini_api_key() -> str:
    return os.environ.get("GEMINI_API_KEY", "").strip()


def get_gemini_model() -> str:
    val = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash").strip()
    if not val or val == "gemini-2.5-flash":
        return "gemini-3.5-flash"
    return val


def get_genai_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key, http_options={"timeout": 20000})


def _dedupe_list_of_dicts(items: list[dict[str, Any]], key: str) -> list[dict[str, Any]]:
    seen: set[str] = set()
    result: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        val = str(item.get(key, "")).strip()
        if not val:
            continue
        norm = val.lower()
        if norm in seen:
            continue
        seen.add(norm)
        result.append(item)
    return result


def _quote_exists_in_text(quote: str, source_text: str) -> bool:
    if not quote or not source_text:
        return False
    clean_q = re.sub(r"\s+", " ", quote.strip().lower().strip("\"'"))
    clean_s = re.sub(r"\s+", " ", source_text.strip().lower())
    if not clean_q or clean_q in ("none", "n/a", "not provided", "missing"):
        return False
    return clean_q in clean_s


def validate_and_normalize_analysis(
    raw: dict[str, Any],
    original_request: str,
    project_title: str,
) -> dict[str, Any]:
    """
    Validate AI JSON output, deduplicate items, verify supporting quotes against
    the original client request, and compute a transparent progress indicator
    (explicitly NOT a statistically validated accuracy score).
    """
    confirmed = _dedupe_list_of_dicts(raw.get("confirmed_requirements") or [], "requirement")
    unclear = _dedupe_list_of_dicts(raw.get("unclear_requirements") or [], "requirement")
    missing = _dedupe_list_of_dicts(raw.get("missing_requirements") or [], "requirement")
    vague_terms = _dedupe_list_of_dicts(raw.get("vague_terms") or [], "term")
    evidence = raw.get("evidence") or []
    questions = _dedupe_list_of_dicts(raw.get("client_questions") or [], "question")
    deliverables = raw.get("deliverables") or []
    pending = [str(x).strip() for x in (raw.get("pending_decisions") or []) if str(x).strip()]
    summary = str(raw.get("project_summary") or "").strip()

    # Verify quotes in confirmed & unclear items; never invent supporting quotes
    manual_verification_count = 0

    for item in confirmed:
        phrase = str(item.get("supporting_phrase") or "").strip()
        if _quote_exists_in_text(phrase, original_request):
            item["verification_status"] = "Evidence-supported"
        else:
            item["supporting_phrase"] = phrase or "No exact quote found"
            item["verification_status"] = "Needs human verification"
            manual_verification_count += 1

    for item in unclear:
        phrase = str(item.get("supporting_phrase") or "").strip()
        if _quote_exists_in_text(phrase, original_request):
            item["verification_status"] = "Evidence-supported (vague)"
        else:
            item["supporting_phrase"] = phrase or "No exact quote found"
            item["verification_status"] = "Needs human verification"
            manual_verification_count += 1

    normalized_evidence: list[dict[str, Any]] = []
    for ev in evidence:
        if not isinstance(ev, dict):
            continue
        phrase = str(ev.get("original_phrase") or "").strip()
        has_quote = _quote_exists_in_text(phrase, original_request)
        status = "Verified in text" if has_quote else "Needs human verification"
        if not has_quote:
            manual_verification_count += 1
        normalized_evidence.append(
            {
                "requirement": str(ev.get("requirement") or "").strip(),
                "original_phrase": phrase if has_quote else (phrase or "No exact quote in request"),
                "classification": str(ev.get("classification") or "Unclear").strip(),
                "explanation": str(ev.get("explanation") or "").strip(),
                "verification_status": status,
            }
        )

    normalized_questions: list[dict[str, Any]] = []
    for idx, q in enumerate(questions):
        prio = str(q.get("priority") or "Medium").strip().title()
        if prio not in ("High", "Medium", "Low"):
            prio = "Medium"
        normalized_questions.append(
            {
                "id": f"q-{idx + 1}",
                "priority": prio,
                "question": str(q.get("question") or "").strip(),
                "reason": str(q.get("reason") or "").strip(),
                "answered": bool(q.get("answered", False)),
                "answer": str(q.get("answer") or "").strip(),
            }
        )

    normalized_deliverables: list[dict[str, Any]] = []
    for idx, d in enumerate(deliverables):
        if isinstance(d, str):
            title = d.strip()
            based_on = "Confirmed requirement"
        elif isinstance(d, dict):
            title = str(d.get("title") or d.get("deliverable") or "").strip()
            based_on = str(d.get("based_on") or "Confirmed requirement").strip()
        else:
            continue
        if title:
            normalized_deliverables.append(
                {
                    "id": f"del-{idx + 1}",
                    "title": title,
                    "based_on": based_on,
                    "completed": False,
                }
            )

    # Progress / completeness indicator (NOT a statistically validated accuracy score)
    total_items = len(confirmed) + len(unclear) + len(missing)
    completeness_pct = round((len(confirmed) / total_items) * 100) if total_items > 0 else 0

    confidence = {
        "evidence_supported_count": len(confirmed),
        "unclear_count": len(unclear),
        "missing_count": len(missing),
        "manual_verification_count": manual_verification_count,
        "completeness_percent": completeness_pct,
        "disclaimer": (
            "Progress indicator only, based on the ratio of confirmed items to total identified "
            "items in this request. Not a statistically validated accuracy score."
        ),
    }

    brief = {
        "project_title": project_title,
        "project_overview": summary or "To be confirmed",
        "confirmed_requirements": [c.get("requirement", "") for c in confirmed],
        "features_and_deliverables": [d["title"] for d in normalized_deliverables],
        "technical_constraints": str(raw.get("technical_constraints") or "To be confirmed").strip(),
        "timeline": str(raw.get("timeline") or "To be confirmed").strip(),
        "responsibilities": str(raw.get("responsibilities") or "To be confirmed").strip(),
        "pending_decisions": pending or ["Confirm missing requirements with client"],
        "questions_requiring_answers": [q["question"] for q in normalized_questions],
    }

    return {
        "analysis": {
            "confirmed_requirements": confirmed,
            "unclear_requirements": unclear,
            "missing_requirements": missing,
            "vague_terms": vague_terms,
            "evidence": normalized_evidence,
            "pending_decisions": pending,
            "project_summary": summary,
            "confidence": confidence,
        },
        "questions": normalized_questions,
        "deliverables": normalized_deliverables,
        "brief": brief,
    }


def build_demo_analysis(project_title: str, client_request: str) -> dict[str, Any]:
    """
    Deterministic Demo Mode analyzer when GEMINI_API_KEY is not configured
    or when the Gemini API is unreachable. Clearly labelled as Demo Mode.
    """
    text = client_request.strip()
    lower = text.lower()

    # Detect phrases actually present in the user's text
    confirmed: list[dict[str, Any]] = []
    unclear: list[dict[str, Any]] = []
    missing: list[dict[str, Any]] = []
    vague_terms: list[dict[str, Any]] = []
    evidence: list[dict[str, Any]] = []
    deliverables: list[dict[str, Any]] = []

    if "shopping website" in lower or "e-commerce" in lower or "ecommerce" in lower:
        phrase = "shopping website" if "shopping website" in lower else "e-commerce"
        confirmed.append({"requirement": "Shopping / e-commerce website", "supporting_phrase": phrase})
        evidence.append({
            "requirement": "Shopping / e-commerce website",
            "original_phrase": phrase,
            "classification": "Confirmed",
            "explanation": "Explicitly requested by the client.",
        })
        deliverables.extend([
            {"title": "Homepage & storefront layout", "based_on": phrase},
            {"title": "Product catalogue / listing page", "based_on": phrase},
            {"title": "Shopping cart workflow", "based_on": phrase},
        ])
    elif "booking" in lower or "appointment" in lower:
        phrase = "book appointments" if "book appointments" in lower else "booking"
        confirmed.append({"requirement": "Online appointment booking", "supporting_phrase": phrase})
        evidence.append({
            "requirement": "Online appointment booking",
            "original_phrase": phrase,
            "classification": "Confirmed",
            "explanation": "Explicitly requested by the client.",
        })
        deliverables.append({"title": "Appointment booking flow", "based_on": phrase})
    elif "dashboard" in lower:
        confirmed.append({"requirement": "Analytics dashboard", "supporting_phrase": "analytics dashboard"})
        deliverables.append({"title": "Analytics dashboard UI", "based_on": "analytics dashboard"})
    else:
        confirmed.append({
            "requirement": "Core web application based on client request",
            "supporting_phrase": text[:80],
        })
        deliverables.append({"title": "Core application prototype", "based_on": "Client request"})

    if "payment" in lower:
        phrase = "payment facilities" if "payment facilities" in lower else "payment"
        confirmed.append({"requirement": "Payment integration", "supporting_phrase": phrase})
        evidence.append({
            "requirement": "Payment integration",
            "original_phrase": phrase,
            "classification": "Confirmed",
            "explanation": "Payment capability is explicitly mentioned, though provider is not.",
        })
        deliverables.append({"title": "Payment gateway integration", "based_on": phrase})

    for vague, reason in [
        ("modern", "Design style, branding, and layout references are not defined."),
        ("as soon as possible", "No specific target launch date or milestone deadline."),
        ("fast", "Performance targets (load time, concurrency) are not quantified."),
        ("simple", "Scope boundaries for 'simple' are not defined."),
    ]:
        if vague in lower:
            unclear.append({"requirement": f"'{vague}' expectation", "supporting_phrase": vague, "reason": reason})
            vague_terms.append({"term": vague, "explanation": reason})
            evidence.append({
                "requirement": f"'{vague}' expectation",
                "original_phrase": vague,
                "classification": "Unclear",
                "explanation": reason,
            })

    missing = [
        {"requirement": "Target launch date / timeline", "impact": "Cannot plan sprint schedule or estimate effort."},
        {"requirement": "User authentication & roles", "impact": "Unclear if customer accounts or guest checkout are needed."},
        {"requirement": "Content & asset responsibility", "impact": "Unclear who provides product copy, images, and branding."},
        {"requirement": "Payment provider preference", "impact": "Stripe, Razorpay, or PayPal integration requirements differ."},
    ]

    questions = [
        {"priority": "High", "question": "What is the expected project delivery date?", "reason": "Clarifies timeline."},
        {"priority": "High", "question": "Which payment methods or gateways should be supported?", "reason": "Defines payment scope."},
        {"priority": "Medium", "question": "Do users need to create accounts or is guest access enough?", "reason": "Defines auth scope."},
        {"priority": "Medium", "question": "Who will provide product/content text and images?", "reason": "Clarifies responsibilities."},
        {"priority": "Low", "question": "Do you have preferred brand colours or reference websites?", "reason": "Clarifies 'modern' design."},
    ]

    raw = {
        "confirmed_requirements": confirmed,
        "unclear_requirements": unclear,
        "missing_requirements": missing,
        "vague_terms": vague_terms,
        "evidence": evidence,
        "client_questions": questions,
        "deliverables": deliverables,
        "project_summary": f"Demo-mode requirement analysis for '{project_title}'. Clarify missing scope items before development.",
        "pending_decisions": [
            "Confirm target delivery date",
            "Select payment gateway",
            "Confirm authentication requirements",
        ],
        "technical_constraints": "To be confirmed",
        "timeline": "To be confirmed",
        "responsibilities": "To be confirmed",
    }

    normalized = validate_and_normalize_analysis(raw, text, project_title)
    normalized["mode"] = "demo"
    normalized["model"] = "demo-rule-engine"
    normalized["banner_message"] = (
        "Demo Mode Active: GEMINI_API_KEY is not configured. Showing deterministic sample analysis. "
        "Add GEMINI_API_KEY to .env for live Gemini AI requirement analysis."
    )
    return normalized


def analyze_client_request(project_title: str, client_request: str) -> dict[str, Any]:
    """
    Analyze a client request using Google Gemini API (google-genai) and return
    validated structured JSON. Falls back cleanly to Demo Mode if key is missing or API fails.
    """
    api_key = get_gemini_api_key()
    if not api_key:
        return build_demo_analysis(project_title, client_request)

    model_name = get_gemini_model()
    prompt = f"""
You are BriefReady, a senior software architect and requirement analyst.
Analyze the following client project request and return STRICTLY valid JSON.

RULES:
1. NEVER present an AI assumption as a confirmed client requirement.
2. Every confirmed or unclear requirement MUST include "supporting_phrase" copied verbatim from the client request.
3. Do NOT invent quotes.
4. Any missing information must be listed under "missing_requirements".
5. Only include deliverables directly supported by confirmed requirements.

PROJECT TITLE: {project_title}
CLIENT REQUEST:
\"\"\"
{client_request}
\"\"\"

Return JSON with this exact schema:
{{
  "project_summary": "1-2 sentence neutral summary",
  "confirmed_requirements": [{{"requirement": "...", "supporting_phrase": "exact quote"}}],
  "unclear_requirements": [{{"requirement": "...", "supporting_phrase": "exact quote", "reason": "..."}}],
  "missing_requirements": [{{"requirement": "...", "impact": "..."}}],
  "vague_terms": [{{"term": "...", "explanation": "..."}}],
  "evidence": [{{"requirement": "...", "original_phrase": "exact quote", "classification": "Confirmed|Unclear", "explanation": "..."}}],
  "client_questions": [{{"priority": "High|Medium|Low", "question": "...", "reason": "..."}}],
  "deliverables": [{{"title": "...", "based_on": "confirmed requirement"}}],
  "pending_decisions": ["..."],
  "technical_constraints": "explicitly stated constraints or To be confirmed",
  "timeline": "explicitly stated timeline or To be confirmed",
  "responsibilities": "explicitly stated responsibilities or To be confirmed"
}}
"""

    try:
        client = get_genai_client(api_key)
        candidates = [model_name] + [
            m for m in ("gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash-lite") if m != model_name
        ]
        response = None
        used_model = model_name
        last_exc: Optional[Exception] = None
        for cand in candidates:
            try:
                response = client.models.generate_content(
                    model=cand,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        temperature=0.2,
                        response_mime_type="application/json",
                    ),
                )
                used_model = cand
                break
            except Exception as exc:
                last_exc = exc
                if any(c in str(exc) for c in ("404", "NOT_FOUND", "503", "UNAVAILABLE", "429")):
                    continue
                raise
        if response is None and last_exc is not None:
            raise last_exc
        raw_text = (response.text or "").strip()
        parsed = json.loads(raw_text)
        normalized = validate_and_normalize_analysis(parsed, client_request, project_title)
        normalized["mode"] = "gemini"
        normalized["model"] = used_model
        normalized["banner_message"] = None
        return normalized
    except Exception as exc:
        demo = build_demo_analysis(project_title, client_request)
        demo["banner_message"] = (
            f"Demo Mode Active: Live Gemini request could not complete ({type(exc).__name__}). "
            "Showing deterministic fallback analysis."
        )
        return demo
