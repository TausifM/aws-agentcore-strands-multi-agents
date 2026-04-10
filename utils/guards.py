import difflib
import re


GENERIC_PREFIXES = [
    "i hear your frustration",
    "i'm here to help",
    "i want to make sure",
    "that's great to hear"
]


def clean_for_comparison(text: str) -> str:
    text = text.lower().strip()

    for prefix in GENERIC_PREFIXES:
        if text.startswith(prefix):
            text = text[len(prefix):].strip()

    text = re.sub(r"\s+", " ", text)
    return text


def is_repetitive(new_response: str, last_response: str, threshold: float = 0.85) -> bool:
    if not last_response:
        return False

    new_clean = clean_for_comparison(new_response)
    last_clean = clean_for_comparison(last_response)

    if len(new_clean) < 40:
        return False

    similarity = difflib.SequenceMatcher(None, new_clean, last_clean).ratio()

    return similarity >= threshold
    
GENERIC_PHRASES = [
    "i'm here to help",
    "let me know how i can assist",
    "please provide more details",
    "i can assist with health insurance inquiries",
    "how can i assist you",
    "happy to help",
]


def detect_generic_fluff(text: str) -> bool:
    if not text:
        return False

    text_lower = text.lower()

    # Exact phrases
    for phrase in GENERIC_PHRASES:
        if phrase in text_lower:
            return True

    # Too vague responses
    if len(text_lower.split()) < 10:
        return True

    # Overly vague patterns
    vague_patterns = [
        r"let me know",
        r"i can help",
        r"assist you",
    ]

    for pattern in vague_patterns:
        if re.search(pattern, text_lower):
            return True

    return False