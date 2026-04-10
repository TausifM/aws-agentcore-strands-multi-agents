import json
import re
import html
from typing import Dict, Any
from db.conversation_nodes import get_node
from engine.nlu import MODEL_ID
from difflib import SequenceMatcher


def normalize_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


STOP_WORDS = {
    "how",
    "to",
    "do",
    "does",
    "i",
    "my",
    "from",
    "the",
    "a",
    "an",
    "about",
    "want",
    "know",
    "is",
    "are",
    "of",
    "for",
}


def normalize_tokens(text: str) -> set[str]:
    """
    Normalize text for FSM quick-reply matching:
    - Decode HTML entities (&amp; → &)
    - Normalize & → and
    - Lowercase
    - Remove punctuation
    """
    if not text:
        return set()

    # ✅ CRITICAL: decode &amp; etc.
    text = html.unescape(text)

    text = text.lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return set(text.split())


def match_menu_or_quick_reply(message: str, menu_node: dict) -> str | None:
    """
    Match against WELCOME / MENU quick replies.
    Returns nextNode if matched, else None.
    """

    msg_tokens = normalize_tokens(message)

    quick_replies = menu_node.get("quickReplies", [])
    for qr in quick_replies:
        next_node = qr.get("nextNode")

        # ✅ 1. Aliases (highest priority)
        for alias in qr.get("aliases", []):
            alias_tokens = normalize_tokens(alias)
            if alias_tokens and alias_tokens <= msg_tokens:
                return next_node

        # ✅ 2. Label match
        label = qr.get("label")
        if label:
            label_tokens = normalize_tokens(label)
            if label_tokens and label_tokens <= msg_tokens:
                return next_node

    return None


# -------------------------------------------------------------------
# ✅ Utility: Safe JSON Extraction from LLM Output
# -------------------------------------------------------------------
def extract_json_object(text: str) -> dict:
    """
    Extract the FIRST JSON object found in a block of text.
    This protects against extra text before/after JSON.
    """
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError("No JSON object found in LLM output")
    return json.loads(match.group())


# -------------------------------------------------------------------
# ✅ LLM Intent Helper (FINAL, SAFE, PRODUCTION-GRADE)
# -------------------------------------------------------------------
def llm_intent_helper(
    message: str,
    fsm_nodes: list[str],  # ✅ valid FSM node_ids only
    bedrock_client,
) -> Dict[str, Any]:
    """
    Use LLM to semantically suggest an FSM node.
    The LLM NEVER executes routing — it only suggests.
    """

    prompt = f"""
You are an intent classifier for an insurance chatbot.

USER MESSAGE:
{message}

AVAILABLE FSM NODES (choose ONLY from this list):
{chr(10).join(fsm_nodes)}

TASK:
Choose the single most relevant FSM node from the list above.

RULES:
- Choose ONLY from the provided node list
- Do NOT invent new node names
- If the message does not clearly map, return null
- Prefer ACTION nodes over MENU nodes when appropriate
- Be conservative — unsure means null

IMPORTANT DISAMBIGUATION RULE:
- If the user indicates a claim was denied, rejected, refused, or not paid, choose CR_DENIED_CLAIMS.
- CR_CLAIMS_SUBMISSION should ONLY be chosen when the user asks how to submit or file a claim.
- If unsure between these two, return null.

Return ONLY valid JSON in this exact format:
{{
  "node_id": "NODE_ID or null",
  "confidence": 0.0,
  "reason": "short explanation"
}}
"""

    try:
        # ------------------------------------------------------------
        # ✅ Invoke Bedrock Model
        # ------------------------------------------------------------
        response = bedrock_client.invoke_model(
            modelId=MODEL_ID,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(
                {
                    "messages": [{"role": "user", "content": prompt}],
                    "anthropic_version": "bedrock-2023-05-31",
                    "temperature": 0.1,
                    "max_tokens": 200,
                }
            ),
        )

        # ------------------------------------------------------------
        # ✅ Parse raw model output
        # ------------------------------------------------------------
        parsed = json.loads(response["body"].read())
        raw_text = parsed["content"][0]["text"].strip()

        # SAFE JSON extraction (fixes "Extra data" error)
        result = extract_json_object(raw_text)

        # ------------------------------------------------------------
        # ✅ Strict Validation
        # ------------------------------------------------------------
        if not isinstance(result, dict):
            raise ValueError("LLM response is not a dictionary")

        node_id = result.get("node_id")
        confidence = result.get("confidence", 0.0)
        reason = result.get("reason", "")

        # Normalize nulls
        if node_id in ("null", "", None):
            node_id = None

        # Validate node id
        if node_id and node_id not in fsm_nodes:
            return {
                "node_id": None,
                "confidence": 0.0,
                "reason": "LLM suggested an unknown FSM node",
            }

        # Normalize confidence
        try:
            confidence = float(confidence)
            confidence = max(0.0, min(1.0, confidence))
        except Exception:
            confidence = 0.0

        return {
            "node_id": node_id,
            "confidence": confidence,
            "reason": reason,
        }

    except Exception as e:
        # ------------------------------------------------------------
        # ✅ Fail SAFE — never break routing
        # ------------------------------------------------------------
        return {
            "node_id": None,
            "confidence": 0.0,
            "reason": f"LLM intent helper failed: {str(e)}",
        }


def normalize_meaning(text: str) -> list[str]:
    """
    Normalize sentence to meaningful tokens only.
    No hard‑coding of domain language.
    """
    text = text.lower()
    text = re.sub(r"[^a-z0-9\s]", " ", text)

    tokens = []
    for word in text.split():
        if word.endswith("s") and len(word) > 3:
            word = word[:-1]  # plural handling
        if word not in STOP_WORDS:
            tokens.append(word)

    return tokens


def semantic_fuzzy_match(message: str, target: str, threshold=0.75) -> bool:
    msg_tokens = normalize_meaning(message)
    tgt_tokens = normalize_meaning(target)

    if not msg_tokens or not tgt_tokens:
        return False

    window_size = min(len(tgt_tokens), len(msg_tokens))

    for i in range(len(msg_tokens) - window_size + 1):
        window = " ".join(msg_tokens[i : i + window_size])
        candidate = " ".join(tgt_tokens)

        ratio = SequenceMatcher(None, window, candidate).ratio()
        if ratio >= threshold:
            return True

    return False


def fuzzy_phrase_match(message: str, candidate: str, threshold: float = 0.75) -> bool:
    """
    Fuzzy but deterministic phrase match.
    Uses difflib ratio, not keywords, not regex tricks.
    """
    msg = normalize_text(message)
    cand = normalize_text(candidate)

    if not msg or not cand:
        return False

    ratio = SequenceMatcher(None, msg, cand).ratio()
    print(f"Comparing '{msg}' to '{cand}' → ratio: {ratio:.2f}")
    return ratio >= threshold


# def match_fsm(message: str, fsm_node: dict) -> bool:
#     """
#     Validate FSM match using REAL DynamoDB data only.
#     """
#     # Node-level aliases
#     for alias in fsm_node.get("aliases", []):
#         if fuzzy_phrase_match(message, alias, 0.80):
#             return True

#     # Title + intent
#     if fsm_node.get("title") and fuzzy_phrase_match(message, fsm_node["title"], 0.80):
#         return True

#     if fsm_node.get("intent") and fuzzy_phrase_match(message, fsm_node["intent"], 0.80):
#         return True

#     # Quick reply labels / aliases
#     for qr in fsm_node.get("quickReplies", []):
#         if qr.get("label") and fuzzy_phrase_match(message, qr["label"], 0.80):
#             return True
#         for a in qr.get("aliases", []):
#             if fuzzy_phrase_match(message, a, 0.80):
#                 return True

#     return False


def match_fsm(message: str, fsm_node: dict) -> bool:
    for alias in fsm_node.get("aliases", []):
        if semantic_fuzzy_match(message, alias, 0.80):
            return True

    if fsm_node.get("title") and semantic_fuzzy_match(message, fsm_node["title"], 0.80):
        return True

    if fsm_node.get("intent") and semantic_fuzzy_match(
        message, fsm_node["intent"], 0.80
    ):
        return True

    return False


# def match_excel(message: str, excel_item: dict) -> bool:
#     title = excel_item.get("title")
#     if not title:
#         return False
#     print(f"Matching Excel: '{message}' against '{title}'")

#     return fuzzy_phrase_match(message, title, 0.75)

# from difflib import SequenceMatcher

# def match_excel(message: str, excel_item: dict) -> bool:
#     title = excel_item.get("title")
#     if not title:
#         return False

#     msg = normalize_text(message)
#     title_norm = normalize_text(title)

#     title_words = title_norm.split()
#     msg_words = msg.split()

#     window_size = len(title_words)

#     # slide over the sentence
#     for i in range(len(msg_words) - window_size + 1):
#         chunk = " ".join(msg_words[i:i + window_size])

#         ratio = SequenceMatcher(None, chunk, title_norm).ratio()
#         if ratio >= 0.75:
#             return True


#     return False
def match_excel(message: str, row: dict) -> bool:
    return semantic_fuzzy_match(message, row.get("title", ""), 0.75)


# def match_faq(message: str, faq: dict) -> bool:
#     question = faq.get("question")
#     if not question:
#         return False
#     print(f"Matching FAQ: '{message}' against '{question}'")

#     return fuzzy_phrase_match(message, question, 0.72)

# def match_faq(message: str, faq: dict) -> bool:
#     question = faq.get("question")
#     if not question:
#         return False

#     msg = normalize_text(message)
#     q_norm = normalize_text(question)

#     q_words = q_norm.split()
#     msg_words = msg.split()

#     window_size = len(q_words)

#     for i in range(len(msg_words) - window_size + 1):
#         chunk = " ".join(msg_words[i:i + window_size])
#         ratio = SequenceMatcher(None, chunk, q_norm).ratio()
#         if ratio >= 0.72:
#             return True


#     return False
def get_active_menu_node(session: dict) -> dict | None:
    """
    Return the nearest MENU node to use for free-text alias matching.
    No hard-coding.
    """
    node_id = session.get("currentNode")
    print(f"Finding active menu node starting from {node_id}")
    visited = set()
    while node_id and node_id not in visited:
        visited.add(node_id)
        node = get_node(node_id)

        if node.get("type") == "MENU":
            return node

        # Walk up the tree if possible
        node_id = node.get("parentMenu")
        print(f"Walking up to parent menu: {node_id}")
    return None


def match_menu_alias(message: str, menu_node: dict) -> str | None:
    """
    Match free-text against MENU quickReply aliases or labels.
    Returns nextNode if matched, else None.
    """
    if menu_node.get("type") != "MENU":
        return None

    for qr in menu_node.get("quickReplies", []):
        # Check label
        label = qr.get("label")
        if label and semantic_fuzzy_match(message, label, 0.78):
            print(f"Matched menu quick reply label: '{label}'")
            return qr.get("nextNode")

        # Check aliases
        for alias in qr.get("aliases", []):
            if semantic_fuzzy_match(message, alias, 0.78):
                return qr.get("nextNode")
            print(f"No match for alias '{alias}'")
    return None


def match_faq(message: str, faq: dict) -> bool:
    return semantic_fuzzy_match(message, faq.get("question", ""), 0.72)


def llm_route_intent(message, metadata, bedrock_client):
    prompt = f"""
You are an intent router for a healthcare insurance assistant.

Choose exactly ONE destination.

FSM actions:
{chr(10).join([f"- {a['id']}: {a['label']}" for a in metadata['fsm_actions']])}

FAQ topics:
{chr(10).join([f"- {f['id']}: {f['title']}" for f in metadata['faq_intents']])}

Predefined / Excel topics:
{chr(10).join([f"- {e['id']}: {e['title']}" for e in metadata['excel_intents']])}

Rules:
- DOING or STARTING something → FSM_ACTION
- ASKING or UNDERSTANDING something → FAQ
- DOCUMENTS, BILLING, STATEMENTS → EXCEL
- Return JSON only

User:
\"\"\"{message}\"\"\"

Return:
{{"type":"FSM_ACTION|FAQ|EXCEL|FALLBACK","id":"<id or null>"}}
"""

    response = bedrock_client.invoke_model(
        modelId=MODEL_ID,
        contentType="application/json",
        accept="application/json",
        body=json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 500,
                "temperature": 0.1,  # Low temperature for consistent classification
                "messages": [{"role": "user", "content": prompt}],
            }
        ),
    )

    parsed = json.loads(response["body"].read())
    return json.loads(parsed["content"][0]["text"])


def llm_answer_with_context(query: str, context: str, bedrock_client) -> str:
    prompt = f"""
Answer the user's question using ONLY the context below.
If the answer is not present, say you don't know.

Context:
{context}

Question:
{query}
"""
    response = bedrock_client.invoke_model(
        modelId=MODEL_ID,
        contentType="application/json",
        accept="application/json",
        body=json.dumps(
            {
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0,
                "max_tokens": 500,
            }
        ),
    )

    parsed = json.loads(response["body"].read())
    return parsed["content"][0]["text"]
