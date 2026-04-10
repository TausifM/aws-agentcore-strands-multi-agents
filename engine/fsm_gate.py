# engine/fsm_gate.py

FSM_SCORE_THRESHOLD = 0.90

def accept_fsm_hit(doc: dict, score: float, message: str) -> bool:
    if score < FSM_SCORE_THRESHOLD:
        return False

    msg_tokens = set(message.lower().split())
    alias_tokens = set(doc["text"].lower().split())

    return len(msg_tokens & alias_tokens) > 0