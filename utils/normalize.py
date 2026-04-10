import re
import unicodedata

def normalize(text: str) -> str:
    if not text:
        return ""

    text = unicodedata.normalize("NFKD", text)
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text)

    return text.strip()


def looks_like_sentence(text: str) -> bool:
    """
    Robustly identifies if a message is a natural sentence 
    vs a short button click or single keyword.
    """
    if not text or not isinstance(text, str):
        return False

    # 1. Normalize and strip punctuation (handles case sensitivity & trailing periods)
    text_clean = text.lower().strip()
    words = re.findall(r'\b\w+\b', text_clean) 

    # 2. Length check: If > 5 words, it's almost always a typed sentence.
    # (Captures: "I love waiting 45 days for a real-time claim update...")
    if len(words) > 5:
        return True

    # 3. Structural markers for short sentences (e.g., "I need help")
    sentence_markers = {
        "i", "my", "me", "we", "our", "they", "it",
        "is", "are", "was", "were", "been", "have", "has", "had",
        "want", "need", "help", "can", "could", "would", "should",
        "why", "how", "when", "where", "who",
        "because", "after", "before", "still", "since",
        "submitted", "denied", "waiting", "update", "issue"
    }

    has_marker = any(w in sentence_markers for w in words)
    has_punctuation = any(text.strip().endswith(p) for p in [".", "?", "!"])

    return has_marker or has_punctuation

# --- Test with your log message ---
# "I love waiting 45 days... It really adds a nice layer of mystery..."
# words = ['i', 'love', 'waiting', '45', 'days', ...] (len > 6) -> returns True

