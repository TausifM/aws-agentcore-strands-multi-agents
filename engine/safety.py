import re

# 1. Categorized Abuse Patterns
# Using regex to catch variants like 'stuuupid' or 'f.u.c.k'
THREAT_PATTERNS = [
    r"(kill|hurt|attack|find) you",
    r"track your (ip|location)",
]

ABUSE_WORDS = {
    "idiot", "stupid", "useless", "moron", "dumb", "trash", "garbage",
    "bitch", "f***o", "fuc", "shit", "asshole" # Add more standard filters here
}

def detect_abuse(text: str) -> bool:
    """
    Combines exact matching, pattern detection, and cleaning to catch abuse.
    """
    if not text:
        return False
        
    # Standardize: Lowercase and remove extra symbols for comparison
    clean_text = text.lower().strip()
    # Remove symbols to catch "f.u.c.k" as "fuck"
    alpha_only = re.sub(r'[^a-zA-Z\s]', '', clean_text)
    words = set(alpha_only.split())

    # 1. Check Exact Word Hits
    if not words.isdisjoint(ABUSE_WORDS):
        return True

    # 2. Check Threat Patterns (Regex)
    for pattern in THREAT_PATTERNS:
        if re.search(pattern, clean_text):
            return True

    # 3. Check for "Shouting" (Extreme Aggression)
    # If text is long and 100% uppercase, it's often abusive
    if len(text) > 10 and text.isupper():
        return True

    return False
