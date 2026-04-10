import boto3
import time

table = boto3.resource("dynamodb").Table("SessionState")

DEFAULT_NODE = "CB_MENU"

def get_session(user_id: str) -> dict:
    resp = table.get_item(
        Key={
            "user_id": user_id
        }
    )

    return resp.get("Item", {
        "user_id": user_id,
        "current_node": DEFAULT_NODE,
        "fallback_count": 0,
        "last_intents": [],
        "nlu_source": "HYBRID",
        "session_status": "ACTIVE",
        "created_at": int(time.time())
    })

def save_session(session: dict):
    now = int(time.time())
    session["updated_at"] = now
    session["ttl"] = now + 1800  # 30 min expiry
    table.put_item(Item=session)
