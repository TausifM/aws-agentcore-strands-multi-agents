"""
Context-Aware Response Builder
Generates contextual responses based on conversation history
"""
from utils.normalize import normalize
from config.capabilities import get_enabled_capabilities

def build_related_topics_response(chat_history: list, current_topic: str | None = None) -> dict:  
    
    # Extract topics from recent conversation using capabilities dynamically
    discussed_capabilities = []
    recent_messages = chat_history[-4:] if chat_history else []
    
    # Get all capabilities
    all_capabilities = get_enabled_capabilities()
    
    # Check which capabilities were discussed
    for turn in recent_messages:
        content = turn.get("content", "").lower()
        
        for cap in all_capabilities:
            # Check if any keyword from this capability appears in conversation
            cap_keywords = [kw.lower() for kw in cap.get("keywords", [])]
            if any(keyword in content for keyword in cap_keywords):
                if cap not in discussed_capabilities:
                    discussed_capabilities.append(cap)
                    break
    
    # Build contextual response dynamically
    if discussed_capabilities:
        response_parts = []
        
        # For each discussed capability, show related subtopics
        for cap in discussed_capabilities[:2]:  # Show top 2 discussed topics
            cap_name = cap.get("name", "")
            cap_desc = cap.get("description", "")
            cap_keywords = cap.get("keywords", [])[:4]  # Top 4 keywords as subtopics
            
            response_parts.append(
                f"**Related to {cap_name}:**\n"
                f"{cap_desc}\n\n"
                f"Subtopics:\n" +
                "\n".join([f"• {kw.title()}" for kw in cap_keywords])
            )
        
        # Add navigation options for OTHER capabilities (not already discussed)
        other_capabilities = [cap for cap in all_capabilities if cap not in discussed_capabilities]
        
        if other_capabilities:
            nav_options = []
            for cap in other_capabilities[:3]:
                nav_options.append(f"• {cap.get('name', '')}")
            
            response_parts.append(
                "\n**Explore Other Topics:**\n" + 
                "\n".join(nav_options)
            )
        
        full_response = "\n\n".join(response_parts)
        
        return {
            "message": full_response,
            "contextual": True,
            "main_topic": discussed_capabilities[0].get("name", "") if discussed_capabilities else ""
        }
    
    # Generic fallback - show all capabilities dynamically
    response = "Here are the topics I can help you with:\n\n"
    
    for cap in all_capabilities:
        cap_name = cap.get('name', '')
        cap_desc = cap.get('description', '')
        response += f"**{cap_name}**\n{cap_desc}\n\n"
    
    response += "Which topic interests you?"
    
    return {
        "message": response,
        "contextual": False,
        "main_topic": None
    }


def detect_show_related_topics_request(message: str) -> bool:
    """
    Detect if user is asking to show related topics
    """
    normalized = normalize(message)
    
    patterns = [
        "show related topics",
        "related topics",
        "what else",
        "more topics",
        "other topics",
        "similar topics"
    ]
    
    return any(pattern in normalized for pattern in patterns)


def enhance_quick_replies_with_context(
    quick_replies: list[str],
    chat_history: list,
    current_response: str
) -> list[str]:
       
    response_lower = current_response.lower()
    contextual_replies = []
    
    # Dynamically match response content to capabilities
    all_capabilities = get_enabled_capabilities()
    
    for cap in all_capabilities:
        cap_keywords = [kw.lower() for kw in cap.get("keywords", [])]
        cap_name = cap.get("name", "")
        
        # If this capability's keywords appear in response, suggest navigation
        if any(keyword in response_lower for keyword in cap_keywords):
            nav_option = f"Go to {cap_name}"
            if nav_option not in quick_replies and nav_option not in contextual_replies:
                contextual_replies.append(nav_option)
                break  # Only add one navigation option
    
    # Add "Show related topics" if not already there
    if "Show related topics" not in quick_replies and len(chat_history) > 2:
        contextual_replies.append("Show related topics")
    
    # Combine contextual + original, deduplicate
    enhanced = []
    for reply in contextual_replies + quick_replies:
        if reply not in enhanced:
            enhanced.append(reply)
    
    # Ensure Main Menu is always last
    if "Main Menu" in enhanced:
        enhanced.remove("Main Menu")
    enhanced.append("Main Menu")
    
    return enhanced[:3] 
