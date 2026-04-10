# nlu/deterministic.py

INTENT_KEYWORDS = {
    "DENTAL": ["dental"],
    "VISION": ["vision"],
    "HEARING": ["hearing"],
    "MEDICARE": ["medicare", "supplement"],
    "ACTIVE_FITNESS": ["fitness", "renew active"],
    "SOMETHING_ELSE": ["agent", "representative", "help", "human"]
}

def detect_deterministic(text: str) -> list[str]:
    text = text.lower()
    return [
        intent for intent, keys in INTENT_KEYWORDS.items()
        if any(k in text for k in keys)
    ]
