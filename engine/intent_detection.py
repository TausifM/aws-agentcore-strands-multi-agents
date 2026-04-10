"""
Intent Detection - Distinguish between informational questions vs action requests
"""
import re
from utils.normalize import normalize

# Informational question patterns
INFORMATIONAL_PATTERNS = [
    r"\b(what is|what are|what's)\b",
    r"\b(explain|tell me about|describe)\b",
    r"\b(how does|how do|how can)\b",
    r"\b(why|when|where)\b",
    r"\b(definition of|meaning of)\b",
    r"\b(difference between|differ from)\b",  # Added for "what's the difference"
    r"\b(learn about|understand)\b",
    r"\b(information on|details about)\b",
    r"\b(can you explain|help me understand)\b",  # Added clarification patterns
]

# Action request patterns
ACTION_PATTERNS = [
    r"\b(show me|take me to|go to|navigate to)\b",
    r"\b(submit|file|upload)\b",
    r"\b(pay|payment|make a payment)\b",
    r"\b(check status|view|see my)\b",
    r"\b(change|update|modify)\b",
    r"\b(cancel|refund)\b",
]

# Assistance request patterns (need help but want guidance, not just menu)
ASSISTANCE_PATTERNS = [
    r"\b(help me|help with|assist me|assist with)\b",
    r"\b(i need help|need assistance)\b",
    r"\b(guide me|walk me through)\b",
]

# Question indicators (stronger signal for informational)
QUESTION_INDICATORS = [
    r"\?$",  # Ends with question mark
    r"^(what|how|why|when|where|who)\b",  # Starts with question word
]


def detect_intent_type(message: str) -> str:
    """
    Detect if message is informational question or action request
    
    Returns:
        "informational" - User wants to learn/understand
        "assistance" - User needs help/guidance (hybrid: answer + navigation)
        "action" - User wants to do something or navigate
        "ambiguous" - Could be either, default to informational
    """
    normalized = normalize(message)
    
    # 🔥 PRIORITY 1: Check question indicators FIRST (strongest signal)
    for pattern in QUESTION_INDICATORS:
        if re.search(pattern, normalized):
            return "informational"
    
    # 🔥 PRIORITY 2: Check informational patterns (what/how/explain/difference)
    info_score = sum(1 for p in INFORMATIONAL_PATTERNS if re.search(p, normalized))
    if info_score >= 1:
        return "informational"
    
    # 🔥 PRIORITY 3: Check for assistance requests
    for pattern in ASSISTANCE_PATTERNS:
        if re.search(pattern, normalized):
            return "assistance"
    
    # Count action matches
    action_score = sum(1 for p in ACTION_PATTERNS if re.search(p, normalized))
    
    # Strong action signal
    if action_score >= 1:
        return "action"
    
    # If message is very short (1-3 words), likely navigation
    word_count = len(normalized.split())
    if word_count <= 3 and action_score == 0 and info_score == 0:
        return "action"
    
    # Default to informational for longer questions
    return "informational"


def should_answer_with_llm(message: str, current_node: str = "WELCOME") -> bool:
    """
    Determine if LLM should answer directly vs routing to menu
    
    Args:
        message: User's message
        current_node: Current FSM node (WELCOME vs submenu)
        
    Returns:
        True if LLM should answer, False if should route to menu
    """
    intent = detect_intent_type(message)
    
    # Always let LLM answer informational questions
    if intent == "informational":
        return True
    
    # Assistance requests get LLM guidance + menu options (hybrid)
    if intent == "assistance":
        return True
    
    # If at WELCOME and it's an action request, show menu
    # If in a submenu and it's an action request, let LLM help with specific action
    if intent == "action":
        return current_node != "WELCOME"
    
    # Ambiguous - default to LLM answer
    return True


def extract_topics_from_question(message: str) -> list[dict]:
    """
    Extract topics mentioned in an informational question
    Useful for providing comprehensive multi-topic answers
    
    Returns list of topic dictionaries with structure:
    [{"topic": "medical_bills", "node": "CR_MENU", "keywords": [...]}]
    """
    normalized = normalize(message)
    topics = []
    
    # Topic keywords mapping with node assignments
    TOPIC_KEYWORDS = {
        "medical_bills": {
            "keywords": ["medical bill", "hospital bill", "doctor bill", "billing", "bill payment"],
            "node": "CR_MENU"
        },
        "prescriptions": {
            "keywords": ["prescription", "medication", "pharmacy", "drug", "refill"],
            "node": "RX_MENU"
        },
        "order_tracking": {
            "keywords": ["tracking", "order status", "track order", "delivery", "shipment"],
            "node": "ORDER_TRACKING_MENU"
        },
        "claims": {
            "keywords": ["claim", "reimbursement", "eob", "explanation of benefits"],
            "node": "CR_MENU"
        },
        "coverage": {
            "keywords": ["coverage", "covered", "benefits", "plan", "insurance"],
            "node": "BENEFITS_MENU"
        },
        "payments": {
            "keywords": ["payment", "premium", "pay", "due", "balance"],
            "node": "PAYMENT_MENU"
        },
        "deductible": {
            "keywords": ["deductible", "out of pocket", "copay", "coinsurance"],
            "node": "CR_MENU"
        },
    }
    
    for topic_name, topic_data in TOPIC_KEYWORDS.items():
        if any(keyword in normalized for keyword in topic_data["keywords"]):
            topics.append({
                "topic": topic_name,
                "node": topic_data["node"],
                "keywords": topic_data["keywords"],
                "name": topic_name.replace("_", " ").title()
            })
    
    return topics
