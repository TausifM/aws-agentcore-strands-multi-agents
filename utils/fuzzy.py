from difflib import get_close_matches, SequenceMatcher
from utils.normalize import normalize


def fuzzy_match(word: str, candidates: list[str], cutoff: float = 0.75) -> str | None:
    """
    Returns best fuzzy match for misspelled words.
    Handles minor typos, missing letters, swapped characters.
    """

    word_norm = normalize(word)

    if not word_norm or not candidates:
        return None

    best_match = None
    best_score = 0

    for candidate in candidates:
        cand_norm = normalize(candidate)

        # 1️⃣ Direct similarity score
        similarity = SequenceMatcher(None, word_norm, cand_norm).ratio()

        # 2️⃣ Bonus scoring for substring match
        if word_norm in cand_norm or cand_norm in word_norm:
            similarity += 0.1

        # 3️⃣ Light plural normalization
        if word_norm.rstrip("s") == cand_norm.rstrip("s"):
            similarity += 0.1

        if similarity > best_score and similarity >= cutoff:
            best_score = similarity
            best_match = candidate

    return best_match