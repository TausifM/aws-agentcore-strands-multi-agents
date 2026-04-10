def build_context(event, user_message, intent, confidence):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})

    return {
        "lastIntent": intent,
        "message": user_message,
        "userId": claims.get("sub", "anonymous"),
        "sessionId": event.get("headers", {}).get("x-session-id", "default"),
        "channel": "web",
        "locale": event.get("headers", {}).get("accept-language", "en-US"),
        "confidence": confidence,
        "metadata": {
            "conversationId": event.get("headers", {}).get("x-conversation-id")
        }
    }
