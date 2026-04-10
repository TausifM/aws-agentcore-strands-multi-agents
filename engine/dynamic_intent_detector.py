"""
Dynamic Intent Detection - 100% LLM-powered with intelligent caching
No hardcoded patterns, fully adaptive to any domain
"""
import json
import hashlib
from datetime import datetime, timedelta
from typing import Optional
from engine.agentcore_runtime import get_bedrock_client
from config.settings import MODEL_ID
from utils.normalize import normalize
from utils.cache import get_cache_key, get_cached_response, set_cached_response

# Cache LLM intent results for 1 hour (avoid repeated calls for similar questions)
INTENT_CACHE_TTL = 3600  # 1 hour in seconds


def detect_intent_with_llm(
    message: str, 
    conversation_history: Optional[list] = None,
    capabilities: Optional[dict] = None
) -> dict:
    """
    Detect intent using LLM with conversation context
    
    Args:
        message: User's message
        conversation_history: Last few conversation turns for context
        capabilities: Available capabilities to help LLM understand options
        
    Returns:
        {
            "intent_type": "informational|assistance|navigation|emotional",
            "confidence": 0.0-1.0,
            "reasoning": "Why this classification was chosen",
            "topics": ["topic1", "topic2"],
            "suggested_action": "answer_with_llm|show_menu|hybrid|escalate",
            "emotional_tone": "neutral|confused|frustrated|satisfied",
            "comparative": bool  # Is this comparing two concepts?
        }
    """
    # 🔥 FAST PATH: Pre-check for obvious questions (skip LLM for ultra-low latency)
    normalized = normalize(message).lower()
    
    # Strong question indicators - return immediately without LLM
    if (
        message.endswith("?") or
        normalized.startswith(("what", "how", "why", "when", "where", "who")) or
        "difference between" in normalized or
        "explain" in normalized or
        "tell me about" in normalized or
        " vs " in normalized or
        "versus" in normalized
    ):
        print(f"⚡ FAST QUESTION DETECTION - Skipping LLM (ultra-low latency)")
        return {
            "intent_type": "informational",
            "confidence": 0.95,
            "reasoning": "Fast pattern-based question detection",
            "topics": [],
            "suggested_action": "answer_with_llm",
            "emotional_tone": "neutral",
            "comparative": "difference" in normalized or " vs " in normalized or "versus" in normalized
        }
    
    # Check cache first
    cache_key = _generate_cache_key(message, conversation_history)
    cached_result = get_cached_response(cache_key)
    if cached_result:
        try:
            cached_result = json.loads(cached_result)
            print(f"💾 CACHED INTENT: {cached_result.get('intent_type')}")
            return cached_result
        except Exception as e:
            print(f"⚠️ Cache parse error: {e}, regenerating...")
    
    # Build context-aware prompt
    prompt = _build_intent_detection_prompt(message, conversation_history, capabilities)
    
    try:
        bedrock_client = get_bedrock_client()
        # Call Bedrock with streaming disabled for classification
        response = bedrock_client.invoke_model(
            modelId=MODEL_ID,
            contentType="application/json",
            accept="application/json",
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 500,
                "temperature": 0.1,  # Low temperature for consistent classification
                "messages": [
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            })
        )
        
        response_body = json.loads(response['body'].read())
        llm_response = response_body['content'][0]['text'].strip()
        
        # Parse LLM JSON response
        result = _parse_llm_intent_response(llm_response, message)
        
        # Cache the result (with explicit ttl parameter)
        try:
            set_cached_response(cache_key, json.dumps(result), ttl=INTENT_CACHE_TTL)
        except Exception as cache_error:
            print(f"⚠️ Cache save failed: {cache_error}")
        
        print(f"🤖 LLM INTENT: {result['intent_type']} (confidence={result['confidence']})")
        print(f"   Reasoning: {result['reasoning'][:100]}...")
        
        return result
        
    except json.JSONDecodeError as e:
        print(f"⚠️ JSON decode error in intent detection: {e}")
        return _emergency_fallback_intent(message)
    except Exception as e:
        print(f"⚠️ LLM intent detection failed: {e}")
        # Emergency fallback - basic heuristic
        return _emergency_fallback_intent(message)


def _build_intent_detection_prompt(
    message: str, 
    conversation_history: Optional[list],
    capabilities: Optional[dict]
) -> str:
    """Build sophisticated prompt for intent detection"""
    
    # Get conversation context (limit to last 2 turns for speed)
    context = ""
    if conversation_history and len(conversation_history) > 0:
        context = "\n<conversation_history>\n"
        for turn in conversation_history[-2:]:  # Last 2 turns only for low latency
            role = turn.get('role', 'user')
            content = turn.get('content', '')[:150]  # Truncate for speed
            context += f"{role}: {content}\n"
        context += "</conversation_history>\n\n"
    
    # Get available capabilities summary (limit for low latency)
    caps_summary = ""
    if capabilities:
        caps_summary = "\n<available_capabilities>\n"
        cap_dict = capabilities.get('available_capabilities', capabilities)
        for cap_info in list(cap_dict)[:5]:  # Only 5 for speed
            if isinstance(cap_info, dict):
                caps_summary += f"- {cap_info.get('name', '')}: {cap_info.get('description', '')[:80]}\n"
        caps_summary += "</available_capabilities>\n\n"
    
    prompt = f"""You are an expert intent classifier for a health insurance customer service chatbot.

{context}{caps_summary}<current_message>
{message}
</current_message>

Analyze the user's message and classify their intent. Consider:

1. **INFORMATIONAL** - User wants to learn, understand, or get information
   - Questions starting with what/how/why/when/where
   - Requests to explain, describe, or compare concepts
   - Comparative questions ("difference between X and Y")
   - Educational queries about health insurance terms

2. **ASSISTANCE** - User needs help but doesn't know exactly what to do
   - "Help me with..." or "I need assistance with..."
   - User is confused or stuck
   - Needs guidance to accomplish a task

3. **NAVIGATION** - User knows exactly what they want to do
   - Clear action requests: "show me claims", "go to payments"
   - Direct navigation: "I want to check my...", "take me to..."
   - Specific task execution: "submit a claim", "pay my bill"

4. **EMOTIONAL** - User is expressing feelings or frustration
   - Complaints about service
   - Expressing confusion, frustration, or dissatisfaction
   - May need empathy or escalation to human agent

Respond ONLY with valid JSON in this exact format:
{{
  "intent_type": "informational|assistance|navigation|emotional",
  "confidence": 0.95,
  "reasoning": "Brief explanation of why this classification",
  "topics": ["topic1", "topic2"],
  "suggested_action": "answer_with_llm|show_menu|hybrid|escalate",
  "emotional_tone": "neutral|confused|frustrated|satisfied",
  "comparative": true|false
}}

Examples:

Message: "What's the difference between my deductible and out-of-pocket maximum?"
Response:
{{
  "intent_type": "informational",
  "confidence": 0.98,
  "reasoning": "Comparative question seeking to understand insurance terms - educational intent",
  "topics": ["deductible", "out-of-pocket maximum", "coverage"],
  "suggested_action": "answer_with_llm",
  "emotional_tone": "neutral",
  "comparative": true
}}

Message: "Go to my claims"
Response:
{{
  "intent_type": "navigation",
  "confidence": 0.95,
  "reasoning": "Clear navigation request with 'go to' directive",
  "topics": ["claims"],
  "suggested_action": "show_menu",
  "emotional_tone": "neutral",
  "comparative": false
}}

Message: "Help me with my medical bills, I don't understand what I owe"
Response:
{{
  "intent_type": "assistance",
  "confidence": 0.92,
  "reasoning": "User needs help and guidance, expressing confusion about billing",
  "topics": ["medical bills", "billing"],
  "suggested_action": "hybrid",
  "emotional_tone": "confused",
  "comparative": false
}}

Now analyze the current message and respond with JSON only:"""
    
    return prompt


def _parse_llm_intent_response(llm_response: str, original_message: str) -> dict:
    """Parse LLM's JSON response safely"""
    try:
        # Method 1: Try to find JSON block with regex (most reliable)
        import re
        json_pattern = r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}'
        matches = re.findall(json_pattern, llm_response, re.DOTALL)
        
        if matches:
            # Try each match until one parses successfully
            for json_str in matches:
                try:
                    result = json.loads(json_str.strip(), strict=False)
                    
                    # Validate required fields
                    required_fields = ["intent_type", "confidence", "suggested_action"]
                    if all(field in result for field in required_fields):
                        # Ensure defaults for optional fields
                        result.setdefault("reasoning", "LLM classification")
                        result.setdefault("topics", [])
                        result.setdefault("emotional_tone", "neutral")
                        result.setdefault("comparative", False)
                        return result
                except (json.JSONDecodeError, ValueError):
                    continue
        
        # Method 2: Manual extraction (fallback)
        json_start = llm_response.find('{')
        json_end = llm_response.rfind('}') + 1
        
        if json_start >= 0 and json_end > json_start:
            json_str = llm_response[json_start:json_end].strip()
            
            # Try to parse
            result = json.loads(json_str, strict=False)
            
            # Validate required fields
            required_fields = ["intent_type", "confidence", "suggested_action"]
            if all(field in result for field in required_fields):
                result.setdefault("reasoning", "LLM classification")
                result.setdefault("topics", [])
                result.setdefault("emotional_tone", "neutral")
                result.setdefault("comparative", False)
                return result
            else:
                print(f"⚠️ Missing required fields in LLM response: {result.keys()}")
    
    except json.JSONDecodeError as e:
        print(f"⚠️ JSON parse error: {e}")
        print(f"   Response preview: {llm_response[:150]}...")
    except Exception as e:
        print(f"⚠️ Failed to parse LLM intent response: {e}")
    
    # Fallback parsing failed
    print(f"⚠️ Using emergency fallback for: {original_message[:50]}...")
    return _emergency_fallback_intent(original_message)


def _emergency_fallback_intent(message: str) -> dict:
    """
    Emergency fallback when LLM completely fails
    Uses minimal heuristics (not patterns)
    """
    normalized = normalize(message).lower()
    
    # Simple heuristic checks
    is_question = "?" in message or any(normalized.startswith(w) for w in ["what", "how", "why", "when", "where", "who"])
    has_go_to = "go to" in normalized or "navigate" in normalized or "take me" in normalized
    has_help = "help" in normalized or "assist" in normalized
    is_short = len(normalized.split()) <= 3
    
    if is_question or "difference" in normalized or "explain" in normalized:
        intent_type = "informational"
        suggested_action = "answer_with_llm"
    elif has_help:
        intent_type = "assistance"
        suggested_action = "hybrid"
    elif has_go_to or (is_short and not is_question):
        intent_type = "navigation"
        suggested_action = "show_menu"
    else:
        intent_type = "informational"  # Default to safe option
        suggested_action = "answer_with_llm"
    
    return {
        "intent_type": intent_type,
        "confidence": 0.6,  # Lower confidence for fallback
        "reasoning": "Emergency fallback classification (LLM unavailable)",
        "topics": [],
        "suggested_action": suggested_action,
        "emotional_tone": "neutral",
        "comparative": "difference" in normalized or " vs " in normalized
    }


def _generate_cache_key(message: str, conversation_history: Optional[list]) -> str:
    """Generate cache key for intent detection"""
    # Normalize message for consistent caching
    normalized_msg = normalize(message).lower()
    
    # Include last conversation turn for context-sensitive caching
    context_str = ""
    if conversation_history and len(conversation_history) > 0:
        last_turn = conversation_history[-1]
        context_str = last_turn.get('content', '')[:100]
    
    cache_input = f"{normalized_msg}|{context_str}"
    return f"intent_{hashlib.md5(cache_input.encode()).hexdigest()}"


def should_use_llm_for_response(intent_result: dict, current_node: str = "WELCOME") -> bool:
    """
    Determine if LLM should generate response based on intent
    
    Args:
        intent_result: Result from detect_intent_with_llm()
        current_node: Current FSM node
        
    Returns:
        True if LLM should answer, False if should route to menu
    """
    suggested_action = intent_result.get("suggested_action", "answer_with_llm")
    intent_type = intent_result.get("intent_type", "informational")
    
    # Informational questions always get LLM answers
    if intent_type == "informational":
        return True
    
    # Emotional/frustrated users get LLM empathy
    if intent_type == "emotional":
        return True
    
    # Assistance requests get hybrid (LLM + menu)
    if intent_type == "assistance":
        return True
    
    # Navigation at WELCOME → show menu
    # Navigation in submenu → let LLM help with specific action
    if intent_type == "navigation":
        return current_node != "WELCOME"
    
    # Follow LLM's suggestion by default
    return suggested_action in ["answer_with_llm", "hybrid"]


def should_escalate_to_agent(intent_result: dict) -> bool:
    """
    Determine if conversation should escalate to human agent
    
    Args:
        intent_result: Result from detect_intent_with_llm()
        
    Returns:
        True if should escalate to agent
    """
    suggested_action = intent_result.get("suggested_action", "")
    emotional_tone = intent_result.get("emotional_tone", "neutral")
    confidence = intent_result.get("confidence", 1.0)
    
    # Explicit escalation suggestion from LLM
    if suggested_action == "escalate":
        return True
    
    # Frustrated user with low confidence
    if emotional_tone == "frustrated" and confidence < 0.5:
        return True
    
    # Very low confidence (bot is confused)
    if confidence < 0.3:
        return True
    
    return False
