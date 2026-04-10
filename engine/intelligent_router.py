"""
🔥 INTELLIGENT DYNAMIC ROUTER - LLM-powered intent classification
Uses Claude to understand message intent without hardcoded patterns
"""
import json
from typing import List, Dict
from config.capabilities import get_enabled_capabilities
from engine.faq_cache import FAQS, load_faq_data
from utils.normalize import normalize
from engine.intent_detection import detect_intent_type, extract_topics_from_question
from engine.agentcore_runtime import get_bedrock_client
from utils.normalize import normalize
from db.conversation_nodes import get_node
def classify_message_intent_with_llm(message: str, bedrock_client=None) -> dict:
    """
    Use LLM to intelligently classify message intent and extract topics
    
    Returns:
        {
            "intent": "navigation" | "question" | "assistance" | "emotional",
            "topics": ["medical_bills", "prescriptions"],
            "action_type": "view" | "submit" | "pay" | "track" | None,
            "confidence": 0.95
        }
    """
    # Build capability context for the LLM
    capabilities = get_enabled_capabilities()
    capability_list = "\n".join([
        f"- {cap.get('name', 'Unknown')}: {cap.get('description', '')} (keywords: {', '.join([str(k) for k in cap.get('keywords', [])[:5]])})"
        for cap in capabilities
    ])
    
    classification_prompt = f"""You are an intent classifier for an Optum AARP health insurance chatbot.

Available capabilities:
{capability_list}

Classify this member message:
"{message}"

Return ONLY a JSON object with:
{{
    "intent": "navigation" | "question" | "assistance" | "emotional" | "complaint",
    "topics": [list of detected topics from: medical_bills, prescriptions, order_tracking, claims, coverage, payments, deductible, wellness],
    "action_type": "view" | "submit" | "pay" | "track" | "change" | "cancel" | null,
    "emotional_tone": "frustrated" | "confused" | "neutral" | "satisfied" | null,
    "confidence": 0.0-1.0,
    "reasoning": "brief explanation"
}}

Intent types:
- "navigation": Wants to go to a specific menu/section (e.g., "show me claims", "take me to billing")
- "question": Asking for information/explanation (e.g., "what is a deductible?", "how do claims work?")
- "assistance": Needs help doing something (e.g., "help me pay my bill", "guide me through filing a claim")
- "emotional": Expressing frustration/confusion/gratitude (e.g., "this is confusing", "thank you")
- "complaint": Reporting a problem or dissatisfaction

Respond with ONLY the JSON, no other text."""

    try:
        if bedrock_client:
            # Use Bedrock for classification
            response = bedrock_client.invoke_model(
                modelId="anthropic.claude-3-haiku-20240307-v1:0",
                contentType="application/json",
                accept="application/json",
                body=json.dumps({
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 300,
                    "temperature": 0,
                    "messages": [{
                        "role": "user",
                        "content": classification_prompt
                    }]
                })
            )
            
            result = json.loads(response['body'].read())
            content = result['content'][0]['text']
            
            # Parse JSON from response
            classification = json.loads(content)
            return classification
    except Exception as e:
        print(f"⚠️ LLM classification failed: {e}, falling back to pattern-based")
    
    # Fallback to pattern-based if LLM fails
    return fallback_classify_message(message)


def fallback_classify_message(message: str) -> dict:
    """Fallback pattern-based classification if LLM unavailable"""    
    normalized = normalize(message)
    intent_type = detect_intent_type(message)
    topics = extract_topics_from_question(message)
    
    print(f"🔧 FALLBACK CLASSIFICATION: intent_type={intent_type}, topics={topics}")
    
    # Map old intent types to new schema
    intent_map = {
        "informational": "question",
        "assistance": "assistance",
        "action": "navigation"
    }
    
    # Detect action type ONLY if intent is "action" (prevents false positives)
    action_type = None
    if intent_type == "action":
        if "go to" in normalized or "navigate to" in normalized:
            action_type = "view"
        elif "view" in normalized or "show" in normalized or "see" in normalized or "take me to" in normalized:
            action_type = "view"
        elif "submit" in normalized or "file" in normalized:
            action_type = "submit"
        elif "pay" in normalized or "payment" in normalized:
            action_type = "pay"
        elif "track" in normalized or "status" in normalized:
            action_type = "track"
    
    # Detect emotional tone
    emotional_tone = None
    if any(word in normalized for word in ["confus", "don't understand", "not sure", "unclear"]):
        emotional_tone = "confused"
    elif any(word in normalized for word in ["frustrat", "upset", "angry", "ridiculous"]):
        emotional_tone = "frustrated"
    elif any(word in normalized for word in ["thank", "appreciate", "helpful", "great"]):
        emotional_tone = "satisfied"
    else:
        emotional_tone = "neutral"
    
    # Higher confidence for clear patterns
    if intent_type == "assistance":
        confidence = 0.85
    elif intent_type == "action" and action_type == "view":
        # High confidence for clear navigation requests like "go to X"
        confidence = 0.90
    else:
        confidence = 0.7
    
    return {
        "intent": intent_map.get(intent_type, "question"),
        "topics": topics,
        "action_type": action_type,
        "emotional_tone": emotional_tone,
        "confidence": confidence,
        "reasoning": "Fallback pattern-based classification"
    }


# def extract_all_topics_dynamically(message: str) -> list[dict]:
#     """
#     Extract ALL topics mentioned in message with their keywords
    
#     Returns:
#         [
#             {"topic": "medical_bills", "keywords": ["bill", "billing"], "node": "CR_MENU"},
#             {"topic": "prescriptions", "keywords": ["medication", "pharmacy"], "node": "RX_MENU"}
#         ]
#     """
#     normalized = normalize(message)
#     detected_topics = []
    
#     capabilities = get_enabled_capabilities()
    
#     for cap in capabilities:
#         # Check if any keyword from this capability appears in message
#         matched_keywords = []
#         for keyword in cap["keywords"]:
#             keyword_normalized = normalize(keyword)
#             if keyword_normalized in normalized:
#                 matched_keywords.append(keyword)
        
#         if matched_keywords:
#             topic_key = cap.get("name", "").lower().replace(" & ", "_").replace(" ", "_")
#             detected_topics.append({
#                 "topic": topic_key,
#                 "keywords": matched_keywords,
#                 "node": cap.get("node", "WELCOME"),
#                 "name": cap.get("name", "Unknown"),
#                 "description": cap.get("description", "")
#             })
    
#     return detected_topics

def extract_all_topics_dynamically(message: str) -> List[Dict]:
    """
    Fast topic extraction using local capability config + cached FAQ keywords.
    """

    normalized_message = normalize(message)
    if not normalized_message:
        return []

    message_tokens = set(normalized_message.split())
    faq_keyword_hits = set()

    try:
        load_faq_data()
        for faq in FAQS.values():
            if not isinstance(faq, dict):
                continue

            for keyword in faq.get("keywords", []):
                keyword_normalized = normalize(str(keyword))
                if not keyword_normalized:
                    continue

                is_match = (
                    keyword_normalized in normalized_message
                    if " " in keyword_normalized
                    else keyword_normalized in message_tokens
                )
                if is_match:
                    faq_keyword_hits.add(keyword_normalized)
    except Exception as e:
        print(f"⚠️ FAQ keyword load skipped: {e}")

    detected_topics = []

    for cap in get_enabled_capabilities():
        cap_name = cap.get("name", "").strip()
        node_id = cap.get("node", "WELCOME")
        if not cap_name:
            continue

        cap_keywords = [cap_name, *cap.get("keywords", [])]
        normalized_cap_keywords = []
        matched_keywords = []

        for keyword in cap_keywords:
            keyword_normalized = normalize(str(keyword))
            if not keyword_normalized:
                continue

            normalized_cap_keywords.append(keyword_normalized)
            is_match = (
                keyword_normalized in normalized_message
                if " " in keyword_normalized
                else keyword_normalized in message_tokens
            )
            if is_match and keyword_normalized not in matched_keywords:
                matched_keywords.append(keyword_normalized)

        faq_matches = [
            kw for kw in faq_keyword_hits
            if kw in normalized_cap_keywords
        ]

        if not matched_keywords and not faq_matches:
            continue

        topic_key = normalize(cap_name).replace(" ", "_")
        confidence = min(
            0.99,
            0.55 + (0.12 * len(matched_keywords)) + (0.08 * len(faq_matches))
        )

        detected_topics.append({
            "topic": topic_key,
            "node": node_id,
            "name": cap_name,
            "keywords": matched_keywords or faq_matches,
            "confidence": round(confidence, 2)
        })

    detected_topics.sort(key=lambda item: item.get("confidence", 0), reverse=True)
    print(f"🎯 EXTRACTED {len(detected_topics)} TOPICS: {[t.get('topic') for t in detected_topics]}")
    return detected_topics[:3]
    
def get_links_for_all_topics(topics: list[dict], all_links: list) -> list[dict]:
    """
    Match relevant links for ALL detected topics, not just one
    
    Args:
        topics: List of topic dicts from extract_all_topics_dynamically()
        all_links: Full link index
    
    Returns:
        List of relevant links for all topics combined
    """
    
    
    matched_links = []
    matched_urls = set()  # Prevent duplicates
    
    for topic_info in topics:
        # Get all keywords for this topic
        keywords = topic_info.get("keywords", [])
        topic_name = topic_info.get("name", topic_info.get("topic", ""))
        
        # Match links that mention these keywords or topic name
        for link in all_links:
            link_text = normalize(link.get("text", ""))
            link_url = link.get("url", "")
            
            # Skip if already matched
            if link_url in matched_urls:
                continue
            
            # Check if link matches this topic
            if any(normalize(kw) in link_text for kw in keywords):
                matched_links.append(link)
                matched_urls.add(link_url)
            elif normalize(topic_name) in link_text:
                matched_links.append(link)
                matched_urls.add(link_url)
    
    return matched_links


def build_dynamic_quick_replies(
    intent: str,
    topics: list[dict],
    current_node: str = "WELCOME"
) -> list[str]:

    quick_replies = []

    if intent == "navigation":
        # Navigation intent → show menu options from detected nodes
        for topic_info in topics[:2]:
            try:
                node = get_node(topic_info["node"])
                if node and node.get("quickReplies"):
                    quick_replies.extend(node["quickReplies"][:3])
            except Exception:
                pass

    elif intent in ["question", "assistance"]:
        # Informational intent → allow navigation shortcuts
        for topic_info in topics[:2]:
            topic_name = (
                topic_info.get("name")
                or topic_info.get("topic", "").replace("_", " ").title()
            )
            if topic_name:
                quick_replies.append(f"Go to {topic_name}")

        if len(topics) == 1:
            quick_replies.append("Show related topics")

    elif intent == "emotional":
        quick_replies.extend([
            "Connect to an agent"
        ])

    # ✅ Always ensure Main Menu exists
    quick_replies.append("Main Menu")

    # ✅ Deduplicate while preserving order
    seen = set()
    unique_replies = []
    for reply in quick_replies:
        if reply not in seen:
            seen.add(reply)
            unique_replies.append(reply)

    # ✅ Reorder explicitly:
    final_replies = []

    # 1️⃣ Main Menu first
    if "Main Menu" in unique_replies:
        final_replies.append("Main Menu")
        unique_replies.remove("Main Menu")

    # 2️⃣ Everything else except "Show related topics"
    for reply in unique_replies:
        if reply != "Show related topics":
            final_replies.append(reply)

    # 3️⃣ "Show related topics" last (if present)
    if "Show related topics" in unique_replies:
        final_replies.append("Show related topics")

    # ✅ Limit to 4
    return final_replies[:3]

def should_route_to_flow_or_llm(classification: dict) -> str:
    """
    Decide routing strategy based on intelligent classification
    
    Returns:
        "flow" - Route to DynamoDB menu flow
        "llm" - Answer with LLM
        "hybrid" - LLM answer + flow options
        "agent" - Escalate to human agent
    """
    intent = classification["intent"]
    emotional_tone = classification.get("emotional_tone", "neutral")
    confidence = classification.get("confidence", 0.5)
    
    print(f"🎯 ROUTING DECISION: intent={intent}, tone={emotional_tone}, confidence={confidence}")
    
    # ONLY escalate to agent if BOTH low confidence AND frustrated
    # OR extremely low confidence (<0.3)
    if (confidence < 0.3) or (confidence < 0.5 and emotional_tone == "frustrated"):
        print(f"⚠️ AGENT ESCALATION: confidence={confidence}, tone={emotional_tone}")
        return "agent"
    
    # Navigation intent with high confidence -> Direct flow
    if intent == "navigation" and confidence > 0.7:
        print(f"🎯 DIRECT FLOW: navigation with confidence {confidence}")
        return "flow"
    
    # Questions -> LLM answer
    if intent == "question":
        print(f"💡 LLM ANSWER: educational question")
        return "llm"
    
    # Assistance or complaints -> Hybrid (answer + navigation)
    if intent in ["assistance", "complaint"]:
        print(f"🔄 HYBRID: {intent} request")
        return "hybrid"
    
    # Emotional support -> LLM with empathy
    if intent == "emotional":
        print(f"💭 LLM EMPATHY: emotional response")
        return "llm"
    
    # Default to hybrid for safety
    print(f"🔄 HYBRID (default): intent={intent}")
    return "hybrid"
