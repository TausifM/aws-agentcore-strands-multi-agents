"""
Hybrid Response Builder - Combines LLM answers with navigation flows
"""
from db.conversation_nodes import get_node
from typing import List, Dict

def build_topic_to_node_mapping():
    """
    🔥 DYNAMIC TOPIC-TO-NODE MAPPING - Generated from capabilities.py
    Maps topic keywords to their corresponding DynamoDB menu nodes
    """
    from config.capabilities import get_enabled_capabilities
    
    mapping = {}
    
    for cap in get_enabled_capabilities():
        node = cap.get("node")
        keywords = cap.get("keywords", [])
        
        # Map each keyword to the node
        for keyword in keywords:
            # Normalize keyword to use as topic key
            topic_key = keyword.lower().replace(" ", "_").replace("&", "").replace("__", "_").strip("_")
            mapping[topic_key] = node
    
    return mapping


# Lazy load and cache
_TOPIC_TO_NODE_CACHE = None

def get_topic_to_node_mapping():
    """Get cached topic-to-node mapping or build fresh"""
    global _TOPIC_TO_NODE_CACHE
    if _TOPIC_TO_NODE_CACHE is None:
        _TOPIC_TO_NODE_CACHE = build_topic_to_node_mapping()
    return _TOPIC_TO_NODE_CACHE


def get_related_menu_for_topic(topic: str) -> dict | None:
    """
    Get DynamoDB menu node related to a topic
    
    Args:
        topic: Topic identifier (medical_bills, prescriptions, claims, etc.)
    
    Returns node dict or None
    """
    TOPIC_TO_NODE = get_topic_to_node_mapping()
    
    # Try exact match first
    node_id = TOPIC_TO_NODE.get(topic)
    
    # If no exact match, try partial matching
    if not node_id:
        topic_normalized = topic.lower().replace("_", " ")
        for keyword, node in TOPIC_TO_NODE.items():
            if topic_normalized in keyword or keyword in topic_normalized:
                node_id = node
                break
    
    if node_id:
        try:
            return get_node(node_id)
        except:
            return None
    return None

def build_topic_quick_replies(topics: list[str]) -> list[str]:
    """
    Build quick replies based on detected topics
    """
    TOPIC_QUICK_REPLIES = {
        "medical_bills": ["Pay Medical Bill", "Claims Status", "Understand EOB"],
        "prescriptions": ["Track Order", "Refill Prescription", "Find Pharmacy"],
        "order_tracking": ["Track My Order", "Delivery Status", "Contact Pharmacy"],
        "claims": ["Check Claim Status", "Submit Claim", "Appeal Denial"],
        "coverage": ["View Coverage", "Find Doctor", "Plan Benefits"],
        "payments": ["Make Payment", "Payment History", "View Bill"],
        "deductible": ["Coverage Details", "Out-of-Pocket Max", "Plan Benefits"],
    }
    
    replies = []
    for topic in topics:
        if topic in TOPIC_QUICK_REPLIES:
            replies.extend(TOPIC_QUICK_REPLIES[topic])
    
    # 🔥 Deduplicate and limit to 3, no Main Menu in topic replies
    unique_replies = list(dict.fromkeys(replies))[:3]
    return unique_replies if unique_replies else []


# def build_hybrid_response_fast(llm_answer: str, topics: list[str], links: list | None = None) -> dict:
#     """
#     🔥 OPTIMIZED: Build and format hybrid response in one call (no double processing)
    
#     Args:
#         llm_answer: The LLM's educational response
#         topics: List of topics detected in question
#         links: Optional relevant links
    
#     Returns fully formatted hybrid response dict
#     """
#     # Get related menu options for the primary topic
#     related_flows = []
#     quick_replies = []
    
#     for topic in topics[:3]:  # Max 3 topics
#         menu_node = get_related_menu_for_topic(topic)
#         if menu_node:
#             # 🔥 FIX: Extract ACTUAL quick reply labels from DynamoDB node
#             node_quick_replies = menu_node.get("quickReplies", [])
            
#             # Handle both formats: list of strings or list of dicts with "label"
#             options = []
#             for qr in node_quick_replies:
#                 if isinstance(qr, dict):
#                     # DynamoDB format: {"label": "Coverage & Benefits", "nextNode": "CB_MENU", ...}
#                     label = qr.get("label", "")
#                     if label:
#                         options.append(label)
#                         quick_replies.append(label)  # Add to main quick replies
#                 elif isinstance(qr, str):
#                     # Simple string format
#                     options.append(qr)
#                     quick_replies.append(qr)
            
#             if options:
#                 related_flows.append({
#                     "topic": topic,
#                     "menu": menu_node.get("node_id"),
#                     "options": options[:4]  # Top 4 options
#                 })
    
#     # Build enhanced response
#     response = {
#         "type": "LLM_HYBRID_FLOW",
#         "message": llm_answer,
#         "links": links or [],
#         "confidence": 0.92,
#         "educational": True
#     }
    
#     # Add related flows if found
#     if related_flows:
#         response["related_flows"] = related_flows
    
#     # 🔥 Use actual DynamoDB quick replies, not generic topic-based ones
#     # Only add standard navigation if no DynamoDB quick replies found
#     if not quick_replies:
#         quick_replies = ["Show related topics", "Main Menu"]
#     else:
#         # Deduplicate and add standard navigation
#         seen = set()
#         unique_replies = [x for x in quick_replies if not (x in seen or seen.add(x))]
#         quick_replies = unique_replies[:2]  # 🔥 Limit to 2 topic-specific (leave room for Main Menu)
#         quick_replies.append("Main Menu")
    
#     # 🔥 LIMIT TO 3 QUICK REPLIES MAXIMUM
#     response["quickReplies"] = quick_replies[:3]
    
#     # 🔥 Format with flows inline (no second function call needed)
#     if related_flows:
#         flow_text = "\n\n**What would you like to do?**\n"
#         for flow in related_flows:
#             options_text = " | ".join(flow["options"][:3])
#             flow_text += f"• {options_text}\n"
#         response["message"] = response["message"].rstrip() + flow_text
    
#     return response
def build_hybrid_response_fast(llm_answer: str, topics: List[Dict], links: List[Dict]) -> Dict:
    """
    🔥 NO DYNAMODB: Build hybrid response with quick replies from FAQ topics only
    
    Fast path - uses only FAQ data from S3 and LLM text, no DB lookups
    
    Args:
        llm_answer: LLM-generated educational answer
        topics: List of detected topics from capabilities
        links: Matched FAQ links from S3
    
    Returns:
        Hybrid response with LLM answer + topic-based quick replies
    """
    
    # 🔥 TOPIC-BASED QUICK REPLY MAPPING (no DB needed)
    TOPIC_ACTIONS = {
        "claims_and_reimbursements": ["Check Claim Status", "Claims and Reimbursements"],
        "claims": ["Check Claim Status", "Claims and Reimbursements"],
        "claims_status": ["Check Claim", "Claims and Reimbursements"],
        "claims_submission": ["Submit Claim", "Claims and Reimbursements"],
        "coverage_and_benefits": ["View Coverage", "Coverage Details", "Coverage and Benefits"],
        "coverage": ["View Coverage", "Coverage and Benefits"],
        "health_and_wellness": ["View Wellness Programs", "Wellness and Health"],
        "premium_payments": ["Make Payment", "View Statement", "Payment History"],
        "account_profile_settings": ["Account Settings", "Update Profile", "Account Profile"],
        "website_support": ["Website Support", "Connnect to Agent", "Website Help"]
    }
    
    related_flows = []
    all_quick_replies = []
    
    # 🔥 Process ALL topics - build quick replies from topic names
    for topic_info in topics[:3]:  # Max 3 topics
        topic_name = topic_info.get("topic", "")
        topic_display = topic_info.get("name", topic_name.replace("_", " ").title())
        
        # Get quick reply options for this topic
        topic_key = topic_name.lower().replace(" ", "_")
        options = TOPIC_ACTIONS.get(topic_key, [])
        
        # Fallback: use capability name as option
        if not options:
            options = [f"Go to {topic_display}"]
        
        if options:
            related_flows.append({
                "topic": topic_name,
                "name": topic_display,
                "options": options[:4]  # Max 4 per topic
            })
            
            # Collect first option from each topic for quick replies
            if options[0] not in all_quick_replies:
                all_quick_replies.append(options[0])
    
    # 🔥 Build formatted message with ALL topics
    if related_flows:
        formatted_message = llm_answer.strip()
        
        # Add "What would you like to do?" section
        # formatted_message += "\n\n**What would you like to do?**\n"
        
        # # Show options for each topic
        # for flow in related_flows:
        #     topic_display = flow["name"]
        #     options_text = " | ".join(flow["options"])
        #     formatted_message += f"**{topic_display}:** {options_text}\n"
        
        # Add Main Menu
        if "Main Menu" not in all_quick_replies:
            all_quick_replies.append("Main Menu")
        
        return {
            "type": "LLM_HYBRID_FLOW",
            "message": formatted_message,
            "links": links,
            "confidence": 0.92,
            "educational": True,
            "related_flows": related_flows,
            "quickReplies": all_quick_replies[:4],  # Max 4 quick replies
            "multi_topic": len(related_flows) > 1,
            "no_db_lookup": True  # 🔥 Flag - no DynamoDB used
        }
    
    # Fallback if no topics detected
    return {
        "type": "LLM",
        "message": llm_answer,
        "links": links,
        "confidence": 0.88,
        "quickReplies": ["Main Menu"]
    }