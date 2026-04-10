import boto3
from difflib import SequenceMatcher
from utils.normalize import normalize
from db.conversation_nodes import get_node

# DynamoDB table name
FSM_TABLE_NAME = "optum-insight-aarp-dyanmodb"

# Global cache (rebuilt on cold start)
_QUICK_REPLY_INDEX: dict | None = None


def phrase_fuzzy_match(message: str, alias: str, threshold=0.80) -> bool:
    msg = normalize(message)
    ali = normalize(alias)

    msg_tokens = msg.split()
    ali_tokens = ali.split()
    window = len(ali_tokens)

    if len(msg_tokens) < window:
        return False

    for i in range(len(msg_tokens) - window + 1):
        chunk = " ".join(msg_tokens[i:i+window])
        if SequenceMatcher(None, chunk, ali).ratio() >= threshold:
            return True

    return False


# -------------------------------------------------
# 🔨 Build global quick-reply index
# -------------------------------------------------
def build_quick_reply_index() -> dict:
    """
    Build an index of ALL labels and ALL aliases across ALL FSM nodes.

    Returns:
        {
          "vision discount": {
              "node_id": "CB_VISION",
              "from_node": "CB_MENU",
              "label": "Vision Discounts",
              "priority": 10
          },
          ...
        }
    """
    print("🔨 Building global quick reply index...")

    dynamodb = boto3.resource("dynamodb")
    table = dynamodb.Table(FSM_TABLE_NAME)

    index: dict = {}

    # Scan full table (with pagination)
    response = table.scan()
    items = response.get("Items", [])

    while "LastEvaluatedKey" in response:
        response = table.scan(ExclusiveStartKey=response["LastEvaluatedKey"])
        items.extend(response.get("Items", []))

    # Build index
    for node in items:
        node_id = node.get("node_id")
        priority = node.get("priority", 50)

        quick_replies = node.get("quickReplies", []) or []

        for qr in quick_replies:
            if not isinstance(qr, dict):
                continue

            label = qr.get("label")
            next_node = qr.get("nextNode")
            aliases = qr.get("aliases", [])

            if not label or not next_node:
                continue

            # 1️⃣ Index LABEL
            key = normalize(label)
            index.setdefault(key, {
                "node_id": next_node,
                "label": label,
                "from_node": node_id,
                "priority": priority
            })

            # 2️⃣ Index ALIASES (CRITICAL)
            for alias in aliases:
                alias_key = normalize(alias)
                index.setdefault(alias_key, {
                    "node_id": next_node,
                    "label": label,
                    "from_node": node_id,
                    "priority": priority
                })

    print(f"✅ Built quick reply index with {len(index)} entries")
    return index


# -------------------------------------------------
# 🧠 Cached index access
# -------------------------------------------------
def get_quick_reply_index() -> dict:
    global _QUICK_REPLY_INDEX

    if _QUICK_REPLY_INDEX is None:
        _QUICK_REPLY_INDEX = build_quick_reply_index()

    return _QUICK_REPLY_INDEX


# -------------------------------------------------
# 🎯 Main matcher (THIS IS WHAT ROUTER USES)
# -------------------------------------------------

def match_quick_reply_to_node(message: str, current_node_id: str | None = None) -> dict | None:
    index = get_quick_reply_index()
    msg = normalize(message)

    for alias, entry in index.items():
        if phrase_fuzzy_match(msg, alias):
            return entry  # must contain nextNode / node_id

    return None

# -------------------------------------------------
# 🧪 Debug helper (optional)
# -------------------------------------------------
def get_all_quick_reply_labels(node_id: str) -> list[str]:
    """
    Return all labels + aliases from a single node for debugging.
    """
    try:
        node = get_node(node_id)
        labels = []

        for qr in node.get("quickReplies", []):
            if isinstance(qr, dict):
                if qr.get("label"):
                    labels.append(qr["label"])
                for a in qr.get("aliases", []):
                    labels.append(a)

        return labels
    except Exception as e:
        print(f"⚠️ Failed to read quick replies for {node_id}: {e}")
        return []