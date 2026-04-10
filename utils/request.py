import json


class BadRequestError(Exception):
    pass


def parse_chat_request(event: dict) -> dict:
    try:
        body = json.loads(event.get("body", "{}"))
    except Exception:
        raise BadRequestError("Invalid JSON")

    user_id = body.get("userId")
    conversation_id = body.get("conversationId")

    if not user_id or not conversation_id:
        raise BadRequestError("Missing userId or conversationId")

    return {
        "user_id": user_id,
        "conversation_id": conversation_id,
        "is_user_input": bool(body.get("isUserInput", True)),
        "message": body.get("message", "").strip(),
        "channel": body.get("channel", "web"),
        "locale": body.get("locale", "en-US")
    }
