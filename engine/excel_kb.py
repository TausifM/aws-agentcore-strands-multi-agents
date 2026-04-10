# engine/excel_kb.py

import json
import os
from typing import Optional
import boto3
import re
from engine.agentcore_runtime import get_bedrock_client
from engine.llm_utils import generate_excel_rewrite

S3_BUCKET = os.environ["EXCEL_KB_BUCKET"]
S3_KEY = os.environ["EXCEL_KB_KEY"]  # e.g. predefined_content.json

_s3 = boto3.client("s3")
_KB_CACHE = None
_MATCH_CACHE = {}


# -----------------------------
# Load Excel KB from S3 (cached)
# -----------------------------
def load_excel_kb():
    global _KB_CACHE
    if _KB_CACHE is not None:
        return _KB_CACHE

    obj = _s3.get_object(Bucket=S3_BUCKET, Key=S3_KEY)
    data = json.loads(obj["Body"].read())

    _KB_CACHE = [
        {
            "title": row.get("title", "").strip(),
            "text": row.get("text", "").strip(),
        }
        for row in data
        if row.get("title") and row.get("text")
    ]
    return _KB_CACHE


def _normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", text.lower())


# -----------------------------
# Fast token‑overlap scoring
# -----------------------------
def _score_match(message: str, row: dict) -> float:
    msg_tokens = set(_normalize(message).split())
    if not msg_tokens:
        return 0.0

    title_tokens = set(_normalize(row["title"]).split())
    text_tokens = set(_normalize(row["text"][:300]).split())

    title_score = len(msg_tokens & title_tokens) / max(len(title_tokens), 1)
    text_score = len(msg_tokens & text_tokens) / max(len(text_tokens), 1)

    return max(title_score * 1.5, text_score)


# -----------------------------
# Match user message to Excel
# -----------------------------
def match_excel_content(message: str, threshold: float = 0.65):
    cache_key = _normalize(message)
    if cache_key in _MATCH_CACHE:
        return _MATCH_CACHE[cache_key]

    kb = load_excel_kb()
    best = None
    best_score = 0.0

    for row in kb:
        score = _score_match(message, row)
        if score > best_score:
            best_score = score
            best = row

    result = (best, round(best_score, 2))
    _MATCH_CACHE[cache_key] = result
    return result


# -----------------------------
# Match user message to Excel (MULTI-result, ranked)
# -----------------------------
def match_excel_contents(message: str, threshold: float = 0.6):
    """
    Return a ranked list of matching Excel KB entries.

    Each item returned is a dict:
    {
        "source": "excel",
        "title": str,
        "text": str,
        "score": float
    }
    """

    cache_key = _normalize(message)
    if cache_key in _MATCH_CACHE:
        return _MATCH_CACHE[cache_key]

    kb = load_excel_kb()
    matches: list[dict] = []

    for row in kb:
        score = _score_match(message, row)
        if score >= threshold:
            matches.append(
                {
                    "source": "excel",
                    "title": row.get("title", ""),
                    "text": row.get("text", ""),
                    "score": round(score, 2),
                }
            )

    # Sort by relevance (highest first)
    matches.sort(key=lambda x: x["score"], reverse=True)

    _MATCH_CACHE[cache_key] = matches
    return matches


def render_excel_plus_faq(excel_item: dict, faqs: list, detected_language: str):
    sections = []

    sections.append(f"{excel_item.get('title', '')}\n{excel_item.get('text', '')}")

    for faq in faqs[:2]:
        sections.append(f"{faq.get('question','')}\n{faq.get('answer','')[:300]}")

    combined_text = "\n\n---\n\n".join(sections)
    final_answer = generate_excel_rewrite(
        combined_text, bedrock_client=get_bedrock_client()
    )  # No need for LLM here since content is already user-friendly

    return {
        "type": "LLM_HYBRID",
        "message": final_answer,
        "confidence": 0.95,
        "source": "excel+faq",
        "language": detected_language,
        "quickReplies": ["Main Menu"],
    }


def get_excel_topics():
    """
    Returns Excel KB titles only.
    Used ONLY for LLM routing hints.
    """
    try:
        kb = load_excel_kb()
        return [row["title"] for row in kb if row.get("title")]
    except Exception:
        return []


def render_excel_only(excel_item: dict, confidence: float, detected_language: str, intent: Optional[str] = None):
    rewritten_text = generate_excel_rewrite(
        excel_item.get("text", ""), bedrock_client=get_bedrock_client()
    )

    return {
        "type": "LLM",
        "message": rewritten_text,
        "confidence": confidence,
        "source": "excel",
        "language": detected_language,
        "quickReplies": ["Main Menu"],
        "intent": intent,
    }


def render_faq_only(faq: dict, detected_language: str, intent: Optional[str] = None):
    rewritten_text = generate_excel_rewrite(
        faq.get("answer", ""), bedrock_client=get_bedrock_client()
    )

    return {
        "type": "LLM",
        "message": rewritten_text,
        "confidence": 1.0,
        "source": "faq",
        "language": detected_language,
        "quickReplies": ["Main Menu"],
        "intent": intent,
    }