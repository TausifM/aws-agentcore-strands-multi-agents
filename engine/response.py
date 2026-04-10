def build_response(node: dict, source: str, language: str = "en", bedrock_client=None, intent: str | None = None) -> dict:
    """
    Build standardized response from DynamoDB node
    
    Args:
        node: DynamoDB conversation node
        source: 'dynamodb' or other routing source
        language: Target language for translation (default: "en")
        bedrock_client: Bedrock client for translation (optional)
        intent: User's intent type (optional)
    """
    response = {
        "nodeId": node["node_id"],
        "type": node.get("type", "ACTION"),
        "confidence": 1.0 if source == "dynamodb" else 0.7,
        "quickReplies": [qr["label"] for qr in node.get("quickReplies", []) if qr.get("label")],
        "intent": intent
    }
    
    # Add intent if provided
    if intent:
        response["intent"] = intent

    # Add optional fields if present
    optional_fields = ["title", "helpConfig", "nextMessage"]
    for field in optional_fields:
        if field in node:
            response[field] = node[field]

    # Set message
    if "nextMessage" not in node:
        response["message"] = node.get("message", "")
    
    # 🌍 Translate if needed
    if language != "en" and bedrock_client:
        try:
            from engine.language_support import translate_response_with_bedrock, translate_quick_replies
            
            # Translate message
            if response.get("message"):
                response["message"] = translate_response_with_bedrock(
                    response["message"],
                    language,
                    bedrock_client
                )
            
            # Translate title
            if response.get("title"):
                response["title"] = translate_response_with_bedrock(
                    response["title"],
                    language,
                    bedrock_client
                )
            
            # Translate quick replies
            if response.get("quickReplies"):
                response["quickReplies"] = translate_quick_replies(
                    response["quickReplies"],
                    language,
                    bedrock_client
                )
            
            response["language"] = language
            print(f"✅ Node response translated to {language}")
            
        except Exception as e:
            print(f"⚠️ Translation failed: {e}, using English")
            response["language"] = "en"

    return response


def build_llm_response(llm: dict) -> dict:
    """Build response from LLM generation"""
    return {
        "type": "LLM",
        "message": llm.get("text", ""),
        "confidence": llm.get("confidence", 0.5),
        "quickReplies": ["Main Menu"]
    }


def build_suggestion_response(domains: list[str]) -> dict:
    """
    🔥 DYNAMIC SUGGESTION RESPONSE - Uses capabilities.py for labels
    """
    from config.capabilities import get_enabled_capabilities
    
    # Build dynamic label map from capabilities
    label_map = {
        cap.get("node", ""): cap.get("name", "Unknown") 
        for cap in get_enabled_capabilities()
        if cap.get("node")
    }
    
    # Fallback for legacy domain names
    legacy_map = {
        "claims": "Claims & Reimbursements",
        "coverage": "Coverage & Benefits",
        "fitness": "Health & Wellness Programs"
    }
    
    suggestions = []
    for domain in domains:
        # Try node-based lookup first, then legacy
        label = label_map.get(domain) or legacy_map.get(domain) or domain.title()
        suggestions.append(label)

    return {
        "type": "SUGGESTION",
        "message": "I want to make sure I help correctly. Did you mean:",
        "confidence": 0.5,
        "quickReplies": suggestions + ["Main Menu"]
    }
