import re
import time
from utils.normalize import normalize, looks_like_sentence
# Assuming call_agentcore is imported from your NLU module
# from engine.nlu import call_agentcore 

# 1. Configuration Constants
NEG_WORDS = {"angry", "frustrated", "upset", "ridiculous", "hate", "worst", "terrible", "unacceptable", "wrong", "slow", "broken", "useless"}
POS_WORDS = {"thanks", "thank you", "great", "awesome", "perfect", "helpful", "amazing", "appreciate", "excellent", "good"}
SARCASM_TRIGGERS = {"bill", "another", "payment", "charge", "denied", "cost", "waiting", "expensive", "finally"}

def detect_linguistic_signals(text: str) -> str:
    """
    Analyzes structure, punctuation, and formatting to infer tone instantly.
    """
    # Clean string of surrounding quotes and extra whitespace
    text_raw = text.strip().strip('"').strip("'")
    text_clean = text_raw.lower()

    # 1. AGGRESSIVE PUNCTUATION (The "!!" or "???" check)
    # This regex catches !! or ! ! or ? ? even with spaces or quotes nearby
    if re.search(r"([!?]\s*){2,}", text_raw):
        return "Negative"

    # 2. SHOUTING (The "Urgent" Check)
    # We strip symbols/numbers to see if the remaining letters are all CAPS
    alpha_only = re.sub(r'[^a-zA-Z]', '', text_raw)
    if alpha_only.isupper() and len(alpha_only) > 5:
        return "Negative"

    # 3. PASSIVE-AGGRESSIVE DISSONANCE
    if re.search(r"\b(but|however|yet|unfortunately)\b", text_clean):
        return "Sarcastic" 

    # 4. REPETITIVE CHARACTER INTENSITY (e.g., "sooooo")
    if re.search(r"(.)\1{2,}", text_clean):
        return "Negative"

    # 5. SHORT DISMISSIVE RESPONSES
    dismissive_words = {"whatever", "fine", "k", "ok then", "sigh"}
    if text_clean in dismissive_words:
        return "Negative"

    return "Neutral"
# def detect_user_tone(text: str, session_id: str, fast_only: bool = False) -> str:
#     text_raw = text.strip().strip('"').strip("'")
#     text_clean = text_raw.lower()

#     # --- TIER 1: LINGUISTIC (Fast) ---
#     tone = detect_linguistic_signals(text_raw)
#     if tone != "Neutral":
#         return tone

#     # --- TIER 2: KEYWORDS (Fast) ---
#     has_pos = any(w in text_clean for w in POS_WORDS)
#     has_neg = any(w in text_clean for w in NEG_WORDS)
#     has_sarcasm_trigger = any(w in text_clean for w in SARCASM_TRIGGERS)

#     if has_pos and (has_sarcasm_trigger or has_neg): return "Sarcastic"
#     if has_neg: return "Negative"
#     if has_pos and not has_sarcasm_trigger: return "Positive"

#     # --- TIER 3: LLM FALLBACK (Slow) ---
#     if fast_only:
#         return "Neutral"  # Exit early to stay fast for FAQ path

#     if len(text_clean.split()) > 3:
#         return detect_sentiment_llm(text_raw, session_id)

#     return "Neutral"
def detect_user_tone(message: str, conversation_id: str, fast_only=False) -> str:
    msg = message.lower().strip()
    
    # --- 1. EXPANDED POSITIVE TRIGGER LIST ---
    # Added "great news", "finally", "already", "fixed"
    pure_positive = [
        "i love you", "love that", "great work", "thanks", "thank you",
        "great news", "finally", "already", "fixed it", "awesome"
    ]
    
    # "Red Flag" words that usually mean a problem (Added "denied", "wrong")
    negative_context = [
        "waiting", "delay", "days", "weeks", "issue", "problem", 
        "mystery", "broken", "denied", "wrong", "still"
    ]

    # Return Positive if a trigger is found AND no negative context exists
    if any(p in msg for p in pure_positive) and not any(n in msg for n in negative_context):
        return "Positive"

    # --- 2. UPDATED SARCASM HEURISTIC ---
    # Added "great news" and "finally" to catch sarcastic joy
    sarcastic_patterns = [
        "i love", "so glad", "great to", "how nice", "wonderful", 
        "fantastic", "great news", "finally"
    ]
    
    has_positive_start = any(p in msg for p in sarcastic_patterns)
    has_negative_context = any(n in msg for n in negative_context)

    if has_positive_start and has_negative_context:
        return "Sarcastic"

    # --- 3. EXPANDED STANDARD NEGATIVE ---
    # Added "help", "annoying", and "worst"
    negative_words = [
        "frustrated", "angry", "annoyed", "terrible", "worst", 
        "hate", "unhappy", "annoying", "help me"
    ]
    if any(nw in msg for nw in negative_words):
        return "Negative"

    return "Neutral"


# def detect_user_tone(text: str, session_id: str) -> str:
#     """
#     Tiered approach to tone detection: Linguistic -> Keywords -> LLM.
#     """
#     # Basic cleaning to handle quotes and apostrophes correctly
#     text_raw = text.strip().strip('"').strip("'")
#     text_clean = text_raw.lower()
    
#     print(f"DEBUG: Processing Tone for: |{text_raw}|")

#     # --- TIER 1: LINGUISTIC SIGNALS (Fast) ---
#     tone = detect_linguistic_signals(text_raw)
#     if tone != "Neutral":
#         print(f"DEBUG: Tone caught by Tier 1 (Linguistic): {tone}")
#         return tone

#     # --- TIER 2: KEYWORD & CONTEXT LOGIC (Fast) ---
#     has_pos = any(w in text_clean for w in POS_WORDS)
#     has_neg = any(w in text_clean for w in NEG_WORDS)
#     has_sarcasm_trigger = any(w in text_clean for w in SARCASM_TRIGGERS)

#     # Rule A: Sarcasm Detection (Positive word + Negative context)
#     if has_pos and (has_sarcasm_trigger or has_neg):
#         print("DEBUG: Tone caught by Tier 2 (Sarcasm)")
#         return "Sarcastic"
    
#     # Rule B: Direct Negative Match
#     if has_neg: 
#         print("DEBUG: Tone caught by Tier 2 (Negative Keyword)")
#         return "Negative"

#     # Rule C: Direct Positive Match
#     if has_pos and not has_sarcasm_trigger: 
#         print("DEBUG: Tone caught by Tier 2 (Positive Keyword)")
#         return "Positive"

#     # --- TIER 3: LLM FALLBACK (Nuance - Slow) ---
#     # Only use if message is long enough to have hidden meaning
#     if len(text_clean.split()) > 3:
#         print("DEBUG: Tone falling back to Tier 3 (LLM)")
#         return detect_sentiment_llm(text_raw, session_id)

#     return "Neutral"

def detect_sentiment_llm(text: str, session_id: str) -> str:
    prompt = (
        "Classify the sentiment of this health insurance customer. "
        "Options: [Positive, Negative, Neutral, Sarcastic]. "
        "If the user is complaining about a bill or delay using positive words, label as Sarcastic. "
        f"Return ONLY the word.\n\nMessage: {text}"
    )

    try:
        from engine.nlu import call_agentcore # Import here to avoid circular imports
        response = call_agentcore(prompt, session_id)
        raw_answer = response.get("answer", "Neutral").strip().split()[0].replace('.', '')
        tone = raw_answer.capitalize()
        
        valid_tones = ["Positive", "Negative", "Neutral", "Sarcastic"]
        return tone if tone in valid_tones else "Neutral"
    except Exception as e:
        print(f"ERROR in LLM Tone Detection: {e}")
        return "Neutral"
# --- STEP 1: CONTEXTUAL EMPATHY MAP ---
# Map your Node IDs to specific "Sarcastic" or "Negative" phrases
TONE_PHRASES = {
    "CR_MENU": "I hear you—waiting for claim updates is never fun. ",
    "PM_MENU": "I understand the frustration with billing and payments. ",
    "CB_MENU": "I know plan benefits can be confusing; let's simplify this. ",
    "CB_ACTIVE_FITNESS": "I'm sorry there's trouble with your fitness benefits. ",
    "CB_DENTAL": "I understand the frustration with dental coverage. ",
    "CB_VISION": "I hear you—let's get some clarity on your vision plan. ",
    "CB_HEARING": "I'm sorry you're having trouble with hearing benefits. ",
    "HW_MENU": "I want to make sure we get your wellness journey right. ",
    "AP_MENU": "I understand the frustration with account settings. "
}

def apply_human_tone(message: str, node: dict, conversation_id: str) -> dict:
    """
    Robust Tone Applicator: Maps TOPIC_ROUTING nodes to specific empathetic prefixes.
    """
    # 1. Gatekeeper: Only process sentences (ignore "claims", "help", etc.)
    if not looks_like_sentence(message):
        return node

    # 2. Detect Tone (Using the robust version we built)
    tone = detect_user_tone(message,conversation_id, False)
    
    # 3. Safe Node ID Extraction (Handles raw DynamoDB 'S' or clean dicts)
    raw_id = node.get("node_id", "")
    node_id = raw_id.get("S", "") if isinstance(raw_id, dict) else str(raw_id)

    # 4. Determine the Prefix
    prefix = ""

    if tone == "Sarcastic":
        # Pull from our map, fallback to a generic phrase if ID isn't found
        prefix = TONE_PHRASES.get(node_id, "I want to make sure we get this right for you. ")
        
    elif tone == "Negative":
        # Specific empathy for negative feelings
        if "MENU" in node_id:
            prefix = "I'm sorry you're having a difficult time. Let's find a solution. "
        else:
            prefix = "I understand this is frustrating. Let me help you with this. "

    elif tone == "Positive":
        # This fixes your "Great News" log issue
        prefix = "That's great to hear! "

    # 5. Apply to 'message' (Handling DynamoDB 'S' wrapper safely)
    if prefix and "message" in node:
        msg_obj = node["message"]
        
        if isinstance(msg_obj, dict) and "S" in msg_obj:
            msg_obj["S"] = f"{prefix}{msg_obj['S']}"
        elif isinstance(msg_obj, str):
            node["message"] = f"{prefix}{msg_obj}"
            
        print(f"✨ SUCCESS: Applied [{tone}] prefix to [{node_id}]")
            
    return node