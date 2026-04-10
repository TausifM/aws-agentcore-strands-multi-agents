import boto3
from typing import List, Dict
from difflib import SequenceMatcher
import re
import html

dynamodb = boto3.resource("dynamodb")
FSM_TABLE = dynamodb.Table("optum-insight-aarp-dyanmodb")

_NODE_CACHE = {}


def token_similarity(a: str, b: str) -> float:
    """
    Returns similarity score between 0 and 1.
    """
    return SequenceMatcher(None, a, b).ratio()

def stem(word: str) -> str:
    for suf in ("ing", "ion", "s", "es"):
        if word.endswith(suf) and len(word) > 4:
            return word[:-len(suf)]
    return word

# def tokenize(text: str) -> set[str]:
#     return set(normalize(text).split())

def tokenize(text: str) -> set[str]:
    return {stem(w) for w in re.findall(r'\b\w+\b', normalize(text)) if len(w) > 2}  # Only keep tokens longer than 2 characters to reduce noise

def fuzzy_token_subset(
    phrase_tokens: set[str],
    message_tokens: set[str],
    threshold: float = 0.85,
) -> bool:
    """
    Returns True if every phrase token has a close-enough match
    in message tokens.
    """
    for p in phrase_tokens:
        matched = False
        for m in message_tokens:
            if token_similarity(p, m) >= threshold:
                matched = True
                break
        if not matched:
            return False
    return True


SYNONYM_MAP = {
    "refused": "denied",
    "rejected": "denied",
    "declined": "denied",
    "cancelled": "cancel",
}

def normalize(text: str) -> str:
    if not text:
        return ""
    text = html.unescape(text.lower())
    text = text.replace("&amp;", " and ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    words = [SYNONYM_MAP.get(w, w) for w in text.split()]
    return " ".join(words)

def build_fsm_phrase_index(fsm_nodes: list[dict]) -> list[dict]:
    routes = []

    for node in fsm_nodes:
        node_type = node.get("type")
        node_id = node.get("node_id")

        # -------------------------------------------------
        # MENU → quickReplies
        # -------------------------------------------------
        if node_type == "MENU":
            for qr in node.get("quickReplies", []):
                next_node = qr.get("nextNode")

                if qr.get("label"):
                    phrase = normalize(qr["label"])
                    routes.append({
                        "phrase": phrase,
                        "nextNode": next_node,
                        "length": len(phrase.split()),
                        "source": "MENU_LABEL",
                        "parent": node_id,
                    })

                for alias in qr.get("aliases", []):
                    phrase = normalize(alias)
                    routes.append({
                        "phrase": phrase,
                        "nextNode": next_node,
                        "length": len(phrase.split()),
                        "source": "MENU_ALIAS",
                        "parent": node_id,
                    })

        # -------------------------------------------------
        # ✅ ACTION → aliases / title / intent
        # -------------------------------------------------
        if node_type == "ACTION":
            # 1) aliases
            for alias in node.get("aliases", []):
                phrase = normalize(alias)
                routes.append({
                    "phrase": phrase,
                    "nextNode": node_id,
                    "length": len(phrase.split()),
                    "source": "ACTION_ALIAS",
                    "parent": node_id,
                })

            # 2) title
            if node.get("title"):
                phrase = normalize(node["title"])
                routes.append({
                    "phrase": phrase,
                    "nextNode": node_id,
                    "length": len(phrase.split()),
                    "source": "ACTION_TITLE",
                    "parent": node_id,
                })

            # 3) intent string (if present)
            if node.get("intent"):
                phrase = normalize(node["intent"])
                routes.append({
                    "phrase": phrase,
                    "nextNode": node_id,
                    "length": len(phrase.split()),
                    "source": "ACTION_INTENT",
                    "parent": node_id,
                })

    # ✅ Specificity first
    routes.sort(key=lambda r: r["length"], reverse=True)
    return routes

NEGATION_WORDS = {"not", "don't", "dont", "no", "never", "can't", "cant", "cannot", "won't", "wont"}

def negates_intent(message_tokens, phrase_tokens) -> bool:
    return any(
        n in message_tokens and any(p in message_tokens for p in phrase_tokens)
        for n in NEGATION_WORDS
    )

def detect_next_node_from_fsm(
    message: str,
    routes: list[dict],
    telemetry: dict | None = None,
) -> str | None:

    message_tokens = tokenize(message)

    # -------------------------------------------------
    # 1️⃣ Exact token-set containment (fast path)
    # -------------------------------------------------
    for r in routes:
        phrase_tokens = tokenize(r["phrase"])

        if phrase_tokens and phrase_tokens.issubset(message_tokens):
            if negates_intent(message_tokens, phrase_tokens):
                continue # Skip this route if negation is detected
            if telemetry is not None:
                telemetry.update({
                    "layer": "FSM_DYNAMIC_EXACT",
                    "matched_phrase": r["phrase"],
                    "matched_node": r["nextNode"],
                })
            return r["nextNode"]

    # -------------------------------------------------
    # 2️⃣ Light fuzzy matching (fallback only)
    # -------------------------------------------------
    for r in routes:
        phrase_tokens = tokenize(r["phrase"])

        # Skip very short tokens to avoid noise
        if not phrase_tokens or any(len(t) < 4 for t in phrase_tokens):
            continue

        if fuzzy_token_subset(phrase_tokens, message_tokens):
            if telemetry is not None:
                telemetry.update({
                    "layer": "FSM_DYNAMIC_FUZZY",
                    "matched_phrase": r["phrase"],
                    "matched_node": r["nextNode"],
                })
            return r["nextNode"]

    return None


def get_node(node_id: str) -> dict:
    """
    Fetch FSM node from DynamoDB.
    Uses in-memory cache for performance.
    """
    if not node_id:
        raise ValueError("node_id is required")

    # ✅ Cache hit
    if node_id in _NODE_CACHE:
        return _NODE_CACHE[node_id]

    response = FSM_TABLE.get_item(Key={"node_id": node_id})

    item = response.get("Item")
    if not item:
        raise KeyError(f"FSM node not found: {node_id}")

    _NODE_CACHE[node_id] = item
    return item

_NODE_CACHE: Dict[str, Dict] = {}
_ALL_NODES_CACHE: List[Dict] | None = None


def load_all_fsm_nodes(force_reload: bool = False) -> List[Dict]:
    """
    Load ALL FSM nodes from DynamoDB.
    Uses table scan with pagination.
    Cached in memory after first load.

    Call this ONCE at application startup.
    """

    global _ALL_NODES_CACHE

    if _ALL_NODES_CACHE is not None and not force_reload:
        return _ALL_NODES_CACHE

    nodes: List[Dict] = []

    scan_kwargs = {}
    while True:
        response = FSM_TABLE.scan(**scan_kwargs)

        items = response.get("Items", [])
        for item in items:
            node_id = item.get("node_id")
            if node_id:
                # populate both caches
                _NODE_CACHE[node_id] = item
                nodes.append(item)

        # Pagination handling
        last_key = response.get("LastEvaluatedKey")
        if not last_key:
            break

        scan_kwargs["ExclusiveStartKey"] = last_key

    _ALL_NODES_CACHE = nodes
    return nodes
