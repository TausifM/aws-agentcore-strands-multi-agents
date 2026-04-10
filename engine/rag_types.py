# rag_types.py
from typing import TypedDict, Literal

class RagDoc(TypedDict):
    id: str
    text: str
    type: Literal["FSM", "FAQ", "EXCEL"]
    node_id: str | None


def build_fsm_rag_docs(all_fsm_nodes: list[dict]) -> list[RagDoc]:
    docs = []
    for node in all_fsm_nodes:
        node_id = node["node_id"]

        phrases = []
        phrases += node.get("aliases", [])
        phrases.append(node.get("title", ""))
        phrases.append(node.get("intent", ""))

        for qr in node.get("quickReplies", []):
            phrases.append(qr.get("label", ""))
            phrases += qr.get("aliases", [])

        for phrase in phrases:
            if phrase and phrase.strip():
                docs.append({
                    "id": f"fsm:{node_id}:{phrase}",
                    "text": phrase,
                    "type": "FSM",
                    "node_id": node_id,
                })
    return docs

def build_faq_rag_docs(faqs: dict) -> list[RagDoc]:
    docs = []
    for faq in faqs.values():
        docs.append({
            "id": f"faq:{faq['id']}",
            "text": f"{faq['question']} {faq['answer']}",
            "type": "FAQ",
            "node_id": None,
        })
    return docs

def build_excel_rag_docs(rows: list[dict]) -> list[RagDoc]:
    docs = []
    for row in rows:
        docs.append({
            "id": f"excel:{row['title']}",
            "text": f"{row['title']} {row.get('text', '')}",
            "type": "EXCEL",
            "node_id": None,
        })
    return docs