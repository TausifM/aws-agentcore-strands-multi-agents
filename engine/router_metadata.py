from typing import Any

from db.conversation_nodes import get_node
from engine.quick_reply_matcher import get_quick_reply_index
from engine.faq_cache import FAQS
from engine.excel_kb import get_excel_topics

_ROUTER_METADATA_CACHE = None


JsonDict = dict[str, Any]


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]


def _dict_list(value: Any) -> list[JsonDict]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]

def build_router_metadata() -> JsonDict:
    global _ROUTER_METADATA_CACHE
    if _ROUTER_METADATA_CACHE:
        return _ROUTER_METADATA_CACHE

    # -------------------------
    # FSM: actions + menus
    # -------------------------
    fsm_actions: list[JsonDict] = []
    index = get_quick_reply_index()

    seen = set()
    for _, entry in index.items():
        node_id = entry.get("node_id")
        if not isinstance(node_id, str):
            continue
        if node_id in seen:
            continue
        seen.add(node_id)

        node = get_node(node_id)
        if node.get("type") == "ACTION":
            aliases: list[str] = []

            for alias in _string_list(node.get("aliases")):
                if alias.strip():
                    aliases.append(alias.strip())

            for qr in _dict_list(node.get("quickReplies")):
                label = qr.get("label")
                if isinstance(label, str) and label.strip():
                    aliases.append(label.strip())

                for alias in _string_list(qr.get("aliases")):
                    if alias.strip():
                        aliases.append(alias.strip())

            fsm_actions.append({
                "id": node_id,
                "label": node.get("title") or node.get("intent") or node_id,
                 "aliases": aliases,
                "title": node.get("title", ""),
                "intent": node.get("intent", ""),
            })

    # -------------------------
    # FAQ: canonical intents
    # -------------------------
    faq_intents = [
        {
            "id": faq["id"],
            "title": faq["question"],
            "keywords": faq.get("keywords", []),
        }
        for faq in FAQS.values()
        if faq.get("id") and faq.get("question")
    ]

    # -------------------------
    # Excel: predefined topics
    # -------------------------
    excel_intents = [
        {"id": topic.lower().replace(" ", "-"), "title": topic}
        for topic in get_excel_topics()
    ]

    _ROUTER_METADATA_CACHE = {
        "fsm_actions": fsm_actions,
        "faq_intents": faq_intents,
        "excel_intents": excel_intents
    }
    return _ROUTER_METADATA_CACHE