from utils.normalize import normalize

AMBIGUOUS_TERMS = {
    "benefits": [
        {"label": "Coverage & Plan Benefits", "node": "CB_MENU"},
        {"label": "Explanation of Benefits", "node": "CR_EXPLANATION"},
    ]
}

def detect_ambiguity(text: str):
    msg = normalize(text)
    return AMBIGUOUS_TERMS.get(msg)