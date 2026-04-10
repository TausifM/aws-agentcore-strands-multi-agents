import re
import uuid
import json
from difflib import SequenceMatcher
from typing import Optional
from engine.analytics import push_metric
from engine.llm_utils import llm_is_relevant
from utils.genai_observability import GenAIObservability
from db.conversation_nodes import (
    get_node,
    build_fsm_phrase_index,
    load_all_fsm_nodes,
    detect_next_node_from_fsm,
)
from db.session_state import get_session, save_session
from utils.cache import get_cache_key, get_cached_response, set_cached_response
from engine.response import build_response

from engine.small_talk import (
    GREETING_PATTERN,
    AGENT_PATTERN,
    CHITCHAT_PATTERN,
    THANKS_PATTERN,
    GOODBYE_PATTERN,
    NAVIGATION_PATTERN,
    BOT_IDENTITY_PATTERN,
    BOT_ABUSE_PATTERN,
)
from engine.excel_kb import (
    load_excel_kb,
    match_excel_content,
    render_excel_only,
    render_faq_only,
)
from config.capabilities import is_prohibited_topic
from utils.quick_reply_handler import normalize_quick_reply_to_english
from engine.agentcore_runtime import get_bedrock_client
from engine.topic_routing import detect_topic_node
from engine.quick_reply_matcher import get_quick_reply_index, match_quick_reply_to_node
from engine.ambiguity import detect_ambiguity
from utils.normalize import normalize
from engine.faq_cache import FAQS, LINK_INDEX, load_faq_data
from engine.faq_search import (
    find_all_matching_faqs,
)
from engine.llm_utils import generate_excel_rewrite

from engine.language_support import (
    get_language_from_locale,
    translate_response_with_bedrock,
    translate_quick_replies,
)
from engine.context_aware import (
    build_related_topics_response,
    detect_show_related_topics_request,
)
from engine.router_metadata import build_router_metadata
from engine.llm_router import (
    match_menu_or_quick_reply,
    llm_route_intent,
    match_menu_alias,
    match_fsm,
    match_excel,
    match_faq,
    llm_intent_helper,
)

# Import capabilities at module level to avoid unbound variable errors
from config.capabilities import get_enabled_capabilities

# Initialize Observability
try:
    observability = GenAIObservability()
except Exception as e:
    print(f"⚠️ Failed to initialize observability: {e}")
    observability = None


# =====================================================
# Agent detection (always highest priority)
# =====================================================


def fuzzy_label_match(message: str, label: str, threshold: float = 0.75) -> bool:
    """
    Fallback fuzzy match for FSM labels.
    Only used when exact/alias/soft matches fail.
    """
    ratio = SequenceMatcher(
        None, message.lower().strip(), label.lower().strip()
    ).ratio()

    return ratio >= threshold


def sanitize_llm_output(raw: str) -> str:
    if not raw:
        return ""

    # Extract JSON if wrapped
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group())
            if "response" in parsed:
                return parsed["response"]
        except:
            pass

    return raw.strip()


def normalize_for_match(text: str) -> str:
    return " ".join(text.lower().split()).strip()


def _safe_save_session(
    user_id: str, node_id: str, conversation_id: str, **kwargs
) -> None:
    try:
        save_session(user_id, node_id, conversation_id, **kwargs)
    except Exception as e:
        print(f"⚠️ Session save failed: {e}")


# =====================================================
# FSM helpers
# =====================================================


def extract_aliases(qr: dict) -> list[str]:
    aliases = qr.get("aliases", [])
    return aliases if isinstance(aliases, list) else []


# ====================================================
def get_all_menu_nodes():
    """
    Dynamically fetch all MENU-type FSM nodes.
    This avoids hard-coding CB_MENU, HW_MENU, etc.
    """
    menus = []
    capabilities = get_enabled_capabilities() or []
    for cap in capabilities:
        # Capabilities may be strings (node ids) or dicts describing the capability.
        # Safely extract a candidate node_id and skip anything that's not a string.
        node_id = None
        if isinstance(cap, str):
            node_id = cap
        elif isinstance(cap, dict):
            # Try common keys that might reference a node identifier
            node_id = cap.get("node_id") or cap.get("id") or cap.get("nodeId")

        if not isinstance(node_id, str):
            continue

        try:
            node = get_node(node_id)
        except Exception:
            node = None

        if node and node.get("type") == "MENU":
            menus.append(node)
    return menus


def resolve_from_node(node: dict, message: str):
    msg_norm = normalize(message)

    for qr in node.get("quickReplies", []):
        label = qr.get("label", "")
        label_norm = normalize(label)
        aliases = qr.get("aliases", [])

        # 1️⃣ Exact match
        if msg_norm == label_norm:
            return qr.get("nextNode")

        # 2️⃣ Alias match
        for alias in aliases:
            if msg_norm == normalize(alias):
                return qr.get("nextNode")

        # 4️⃣ Fuzzy match
        if fuzzy_label_match(message, label):
            return qr.get("nextNode")

    return None


def extract_fsm_aliases(node: dict) -> set[str]:
    aliases = set()

    for a in node.get("aliases", []):
        aliases.add(a.lower())

    if node.get("title"):
        aliases.add(node["title"].lower())

    if node.get("intent"):
        aliases.add(node["intent"].lower())

    for qr in node.get("quickReplies", []):
        if qr.get("label"):
            aliases.add(qr["label"].lower())
        for a in qr.get("aliases", []):
            aliases.add(a.lower())

    return aliases


import re


def exact_fsm_alias_match(message: str, node: dict) -> bool:
    """
    True only if a DynamoDB FSM alias matches EXACTLY
    as a full phrase in the user message.
    """
    msg = message.lower()

    for alias in extract_fsm_aliases(node):
        # word-boundary exact phrase match
        pattern = rf"\b{re.escape(alias)}\b"
        if re.search(pattern, msg):
            return True

    return False


def message_matches_fsm_domain(message: str, fsm_node: dict) -> bool:
    """
    Validate that the user's message semantically belongs to this FSM node.
    Prevents 'billing statement' from triggering 'account statement'.
    """
    msg = normalize(message)

    # Collect all domain terms for this FSM node
    domain_terms = extract_fsm_aliases(fsm_node)

    if fsm_node.get("title"):
        domain_terms.add(normalize(fsm_node["title"]))

    if fsm_node.get("intent"):
        domain_terms.add(normalize(fsm_node["intent"]))

    for qr in fsm_node.get("quickReplies", []):
        label = qr.get("label")
        if label:
            domain_terms.add(normalize(label))

    # ✅ STRICT RULE:
    # At least one domain term must appear in the message
    return any(term in msg for term in domain_terms)


def resolve_with_scope(current_node, message, session):
    # 1. Try current node
    resolved = resolve_from_node(current_node, message)
    if resolved:
        return resolved

    # 2. Try parent menu (CRITICAL)
    parent_id = current_node.get("parentMenu")
    if parent_id:
        parent_node = get_node(parent_id)
        resolved = resolve_from_node(parent_node, message)
        if resolved:
            session["currentNode"] = parent_id
            return resolved

    return None


def get_effective_menu_node(session: dict) -> dict | None:
    """
    Return the menu node relevant for quick replies.
    Walks up parentMenu if the user is in an ACTION node.
    """
    node_id = (
        session.get("node_id")
        or session.get("current_node_id")
        or session.get("currentNode")
    )

    if not isinstance(node_id, str):
        return None

    try:
        node = get_node(node_id)
    except Exception:
        return None

    # ✅ If already in a MENU, use it
    if node.get("type") == "MENU":
        return node

    # ✅ If in an ACTION, walk up to parentMenu
    parent_menu = node.get("parentMenu")
    if parent_menu:
        try:
            return get_node(parent_menu)
        except Exception:
            return None

    return None


_NODE_CACHE = {}
_MENU_ALIAS_MAP = {}
_SUBMENU_ALIAS_MAP = {}
_ALIASES_READY = False


def get_node_cached(node_id: str):
    if node_id not in _NODE_CACHE:
        _NODE_CACHE[node_id] = get_node(node_id)
    return _NODE_CACHE[node_id]


def build_fsm_alias_maps():
    """
    Builds hierarchical alias maps:
    - MENU aliases (from WELCOME)
    - SUBMENU / ACTION aliases (children)
    """
    global _ALIASES_READY

    index = get_quick_reply_index()

    for alias_key, entry in index.items():
        parent = entry.get("from_node")
        child = entry.get("node_id")

        if not parent or not child:
            continue

        parent_node = get_node_cached(parent)
        child_node = get_node_cached(child)

        token = alias_key.lower().rstrip("s")

        # ✅ MENU aliases (WELCOME → MENU)
        if parent_node.get("type") == "MENU":
            _MENU_ALIAS_MAP.setdefault(parent, set()).add(token)

        # ✅ SUBMENU / ACTION aliases
        if child_node.get("type") in {"MENU", "ACTION"}:
            _SUBMENU_ALIAS_MAP.setdefault(child, set()).add(token)

    _ALIASES_READY = True


def is_greeting(message: str) -> bool:
    return bool(GREETING_PATTERN.search(message.strip().lower()))


def route_to_node(
    node_id,
    user_id,
    conversation_id,
    session,
    detected_language,
    bedrock_client,
    intent=None
):

    previous_node = session.get("node_id")
    node_history = session.get("node_history", [])
    print("Node History:", session.get("node_history"))

    # ✅ PUSH previous node BEFORE navigating
    if previous_node and previous_node != node_id:
        node_history.append(previous_node)

    save_session(
        user_id=user_id,
        node_id=node_id,
        conversation_id=conversation_id,
        history=session.get("history"),
        node_history=node_history,  # ✅ CRITICAL
    )

    # render node as usual
    node = get_node(node_id)
    return build_response(
        node,
        source="dynamodb",
        language=detected_language,
        bedrock_client=bedrock_client,
        intent=intent
    )


def get_all_fsm_nodes():
    """
    Returns FSM node metadata for LLM routing.
    Does NOT return full nodes, only what's needed.
    """
    nodes = []

    # Reuse your quick‑reply index — single source of truth
    index = get_quick_reply_index()

    for _, entry in index.items():
        nodes.append(
            {
                "node_id": entry["node_id"],
                "aliases": [entry["label"]],
            }
        )

    return nodes


def detect_system_intent(message: str) -> str | None:
    msg = message.lower().strip()

    if AGENT_PATTERN.search(msg):
        return "AGENT"

    if GREETING_PATTERN.search(msg):
        return "GREETING"

    if CHITCHAT_PATTERN.search(msg):
        return "CHITCHAT"

    if THANKS_PATTERN.search(msg):
        return "THANKS"

    if GOODBYE_PATTERN.search(msg):
        return "GOODBYE"

    if NAVIGATION_PATTERN.search(msg):
        return "NAVIGATION"

    if BOT_IDENTITY_PATTERN.search(msg):
        return "BOT_IDENTITY"

    if BOT_ABUSE_PATTERN.search(msg):
        return "BOT_ABUSE"

    return None

def handle_greeting(user_id, conversation_id, session, detected_language, bedrock_client):
    return route_to_node("GREETING", user_id, conversation_id, session, detected_language, bedrock_client, intent="GREETING")

def handle_chitchat(user_id, conversation_id, session, detected_language):
    """
    Responds to chit-chat and then returns user to previous context or WELCOME.
    """
    response_text = "I’m doing well, thanks."

    # Decide where to send the user next
    previous_node = session.get("currentNode")
    target_node = previous_node if previous_node else "WELCOME"

    node = get_node(target_node)

    save_session(
        user_id=user_id,
        node_id=target_node,
        conversation_id=conversation_id,
        history=session.get("history"),
    )

    return {
        "type": "WELCOME",
        "message": response_text,
        "followUp": build_response(
            node,
            source="dynamodb",
            language=detected_language,
            intent="SMALL_TALK_HI"
        ),
        "confidence": 1.0,
        "intent": "SMALL_TALK_HI",
    }


def handle_fallback(
    session: dict,
    user_id: str,
    conversation_id: str,
    current_node_id: str,
    detected_language: str = "en",
    intent: Optional[str] = None,

) -> dict:
    context = session.get("context") or {}
    attempts = context.get("fallback_attempts", 0) + 1
    context["fallback_attempts"] = attempts

    save_session(
        user_id=user_id,
        node_id=current_node_id,
        conversation_id=conversation_id,
        history=session.get("history"),
        context=context,
    )

    # 1️⃣ First fallback → reprompt
    if attempts == 1:
        return build_response(
            get_node("FALLBACK_ENTRY"),
            source="dynamodb",
            language=detected_language,
            intent="FALLBACK_FIRST",

        )

    # 2️⃣ Second fallback → previous prompt
    if attempts == 2:
        return build_response(
            get_node("FALLBACK_PREVIOUS"),
            source="dynamodb",
            language=detected_language,
            intent="FALLBACK_SECOND",
        )

    # 3️⃣ Third+ → escalation
    context.pop("fallback_attempts", None)
    save_session(
        user_id=user_id,
        node_id="ESCALATION",
        conversation_id=conversation_id,
        history=session.get("history"),
        context=context,
    )

    return build_response(
        get_node("FALLBACK_ESCALATE"),
        source="dynamodb",
        language=detected_language,
        intent="FALLBACK_ESCALATE",
    )


def reset_fallback(
    session: dict, user_id: str, current_node_id: str, conversation_id: str
) -> None:
    context = session.get("context") or {}
    if "fallback_attempts" in context:
        context.pop("fallback_attempts", None)
        save_session(
            user_id=user_id,
            node_id=current_node_id,
            conversation_id=conversation_id,
            history=session.get("history"),
            context=context,
        )


def handle_request(req: dict) -> dict:
    user_id = req.get("user_id") or f"anonymous-{uuid.uuid4()}"
    message = str(req.get("message", "")).strip()
    locale = req.get("locale", "en-US")

    # ----------------------------
    # Bedrock client
    # ----------------------------
    try:
        bedrock_client = get_bedrock_client()
    except Exception:
        bedrock_client = None

    # ----------------------------
    # Prohibited topics
    # ----------------------------
    prohibited_check = is_prohibited_topic(message)
    if prohibited_check:
        print("🚫 Prohibited Topic Detected:", prohibited_check)

        return {
            "type": "PROHIBITED",
            "message": prohibited_check["redirect"],
            "confidence": 1.0,
            "quickReplies": ["Main Menu"],
        }

    # ----------------------------
    # Language detection
    # ----------------------------
    detected_language = get_language_from_locale(locale, default="en")

    # ----------------------------
    # Translation (non‑English only)
    # ----------------------------
    if detected_language != "en" and bedrock_client:
        try:
            message = translate_response_with_bedrock(message, "en", bedrock_client)
        except Exception:
            pass

    # ----------------------------
    # Load FAQ cache
    # ----------------------------
    try:
        load_faq_data()
    except Exception:
        pass

    # ----------------------------
    # Session
    # ----------------------------
    session = get_session(user_id) or {}

    conversation_id = (
        session.get("conversation_id")
        or session.get("conversationId")
        or str(uuid.uuid4())
    )

    chat_history = session.get("history", [])[-6:]
    print("📜 Chat History:", chat_history)

    # ✅ SINGLE SOURCE OF TRUTH FOR FSM STATE
    current_node_id = (
        session.get("node_id")
        or session.get("current_node_id")
        or session.get("currentNode")
        or "WELCOME"
    )
    print("📍 Current Node ID:", current_node_id)

    ALL_FSM_NODES = load_all_fsm_nodes()
    FSM_ROUTES = build_fsm_phrase_index(ALL_FSM_NODES)
    FSM_CANDIDATE_NODE_IDS = [
        node["node_id"]
        for node in ALL_FSM_NODES
        if node.get("type") in {"MENU", "ACTION"}
    ]
    try:
        current_node = get_node(current_node_id)
    except Exception:
        current_node_id = "WELCOME"
        current_node = get_node("WELCOME")
        _safe_save_session(user_id, current_node_id, conversation_id)

    print("📍 CURRENT NODE:", current_node_id)
    # =====================================================
    # 🔙 BACK / GO BACK HANDLER
    # =====================================================
    BACK_KEYWORDS = {"back", "go back", "previous", "previous menu", "last menu"}

    msg_norm = normalize(message).lower()

    if msg_norm in BACK_KEYWORDS:
        node_history = session.get("node_history", [])

        if node_history:
            previous_node = node_history.pop()  # ⬅️ POP LAST NODE

            # save updated history
            save_session(
                user_id=user_id,
                node_id=previous_node,
                conversation_id=conversation_id,
                history=session.get("history"),
                node_history=node_history
            )

            return route_to_node(
                previous_node,
                user_id,
                conversation_id,
                session,
                detected_language,
                bedrock_client,
                intent="SMALL_TALK_GO_BACK",
            )

        # No history → stay or go to WELCOME
        return route_to_node(
            "WELCOME",
            user_id,
            conversation_id,
            session,
            detected_language,
            bedrock_client,
            intent="SMALL_TALK_GO_BACK"
        )
    # ----------------------------
    # Main Menu shortcuts
    # ----------------------------
    normalized_msg = normalize(message).lower()
    print("Normalized Message for Shortcut Matching:", normalized_msg)
    if normalized_msg in {"main menu", "home", "start over", "restart", "menu"}:
        _safe_save_session(user_id, "WELCOME", conversation_id, history=chat_history)
        return build_response(
            get_node("WELCOME"),
            source="dynamodb",
            language=detected_language,
            bedrock_client=bedrock_client,
            intent="MAIN_MENU",
        )
    
    if "deductible" in normalized_msg or "deductibles" in normalized_msg:
        return route_to_node(
            "CR_DEDUCTIBLE",
            user_id,
            conversation_id,
            session,
            detected_language,
            bedrock_client,
            intent="CR_DEDUCTIBLE"
        )
    
    if any(
        phrase in normalized_msg
        for phrase in ("benefits statement", "benefit statements", "benefits statements")
    ):
        return route_to_node(
            "CR_EXPLANATION",
            user_id,
            conversation_id,
            session,
            detected_language,
            bedrock_client,
            intent="CR_EXPLANATION"
        )

    if normalized_msg in {"account statement", "account profile settings", "account profile setting"}:
        _safe_save_session(user_id, "AP_MENU", conversation_id)
        return build_response(
            get_node("AP_MENU"),
            source="dynamodb",
            language=detected_language,
            bedrock_client=bedrock_client,
            intent="AP_MENU",
        )
    if normalized_msg in {"monthly billing statement"}:
        _safe_save_session(user_id, "PP_BILLING_STATEMENT", conversation_id)
        return build_response(
            get_node("PP_BILLING_STATEMENT"),
            source="dynamodb",
            language=detected_language,
            bedrock_client=bedrock_client,
            intent="PP_BILLING_STATEMENT",
        )

    if any(
        phrase in normalized_msg
        for phrase in ("denied", "denial", "claim denial", "rejected", "refused", "rejection", "declined", "decline")
    ):
        return route_to_node(
            "CR_DENIED_CLAIMS",
            user_id,
            conversation_id,
            session,
            detected_language,
            bedrock_client,
            intent="CR_DENIED_CLAIMS"
        )
    if any(
        phrase in normalized_msg
        for phrase in ("medicare", "medi","medi care", "medicares","medicare supplement")
    ):
        return route_to_node(
            "CB_MEDICARE",
            user_id,
            conversation_id,
            session,
            detected_language,
            bedrock_client,
            intent="CB_MEDICARE"
        )
    if normalized_msg in {"something else"}:
        _safe_save_session(user_id, "ESCALATION", conversation_id)
        return build_response(
            get_node("ESCALATION"),
            source="dynamodb",
            language=detected_language,
            bedrock_client=bedrock_client,
            intent="ESCALATION",
        )
    # ----------------------------
    # Agent escalation
    # ----------------------------
    if any(
        x in normalized_msg
        for x in ["agent", "human", "representative", "speak to someone", "live person"]
    ):
        _safe_save_session(user_id, "ESCALATION", conversation_id)
        return build_response(
            get_node("ESCALATION"),
            source="dynamodb",
            language=detected_language,
            bedrock_client=bedrock_client,
            intent="ESCALATION",
        )

    # ----------------------------
    # System intent
    # ----------------------------
    system_intent = detect_system_intent(message)

    if system_intent == "CHITCHAT":
        return handle_chitchat(user_id, conversation_id, session, detected_language)
    if system_intent == "GREETING":
        return handle_greeting(user_id, conversation_id, session, detected_language, bedrock_client)
    if system_intent == "THANKS":
        return build_response(get_node("THANKS"), source="dynamodb", language=detected_language, intent="THANKS")
    if system_intent == "GOODBYE":
        return build_response(get_node("GOODBYE"), source="dynamodb", language=detected_language, intent="GOODBYE")
    if system_intent == "NAVIGATION":
        return route_to_node("WELCOME", user_id, conversation_id, session, detected_language, bedrock_client, intent="NAVIGATION")
    if system_intent == "BOT_IDENTITY":
        return build_response(get_node("BOT_IDENTITY"), source="dynamodb", language=detected_language, intent="BOT_IDENTITY")
    if system_intent == "BOT_ABUSE":
        return build_response(get_node("BOT_ABUSE"), source="dynamodb", language=detected_language, intent="BOT_ABUSE")

 
    # =====================================================
    # ✅ FSM + LLM ROUTING (FINAL, CORRECT)
    # =====================================================
    # ✅ 1. FSM ACTION (quick replies always win)
    action_match = match_menu_or_quick_reply(message, current_node)
    if action_match:
        reset_fallback(session, user_id, current_node_id, conversation_id)
        print(f"✅ Matched FSM action: {action_match}")
        return route_to_node(
            action_match,
            user_id,
            conversation_id,
            session,
            detected_language,
            bedrock_client,
            intent=f"{action_match.upper()}",
        )

    # ✅ Hard disambiguation that you explicitly approved
    # msg = message.lower().strip()
    # if any(x in msg for x in ["account statement", "account profile settings", "account profile setting"]):
    #     reset_fallback(session, user_id, current_node_id, conversation_id)
    #     return route_to_node("AP_MENU", user_id, conversation_id, session, detected_language, bedrock_client, intent="AP_MENU")
    # if any(x in msg for x in ["monthly billing statement"]):
    #     reset_fallback(session, user_id, current_node_id, conversation_id)
    #     return route_to_node("PP_BILLING_STATEMENT", user_id, conversation_id, session, detected_language, bedrock_client, intent="PP_BILLING_STATEMENT")
    # if any(x in msg for x in ["something else"]):
    #     reset_fallback(session, user_id, current_node_id, conversation_id)
    #     return route_to_node("ESCALATION", user_id, conversation_id, session, detected_language, bedrock_client, intent="ESCALATION")
    # if any(x in msg for x in ["denied claims", "claim denial", "claims denial"]):
    #     reset_fallback(session, user_id, current_node_id, conversation_id)
    #     return route_to_node("CR_DENIED_CLAIMS", user_id, conversation_id, session, detected_language, bedrock_client, intent="CR_DENIED_CLAIMS")

    # try:
    #     all_fsm_nodes = load_all_fsm_nodes()  # DynamoDB scan
    #     FSM_ROUTES = build_fsm_phrase_index(all_fsm_nodes)
    #     print(f"✅ FSM ROUTES BUILT: {len(FSM_ROUTES)} phrases loaded")
    # except Exception as e:
    #     FSM_ROUTES = []
    #     print(f"❌ Failed to build FSM routes: {e}")

    # =====================================================
    # ✅ FSM DYNAMIC ROUTING (PRIMARY)
    # =====================================================
    telemetry = {}

    next_node = detect_next_node_from_fsm(message, FSM_ROUTES, telemetry)

    if isinstance(next_node, str):

        # ✅ Same node → stay / re-render
        if next_node == session.get("node_id"):
            reset_fallback(session, user_id, next_node, conversation_id)
            print(f"✅ Re-rendering current FSM node: {next_node}")
            return route_to_node(
                next_node,
                user_id,
                conversation_id,
                session,
                get_language_from_locale(locale),
                bedrock_client,
                intent=f"{next_node.upper()}",
            )

        # ✅ Transition to new node
        reset_fallback(session, user_id, current_node_id, conversation_id)
        print(f"✅ Transitioning to new FSM node: {next_node}")
        return route_to_node(
            next_node,
            user_id,
            conversation_id,
            session,
            get_language_from_locale(locale),
            bedrock_client,
            intent=f"{next_node.upper()}",
        )

    # =====================================================
    # ✅ LLM INTENT HELPER (SEMANTIC FALLBACK)
    # =====================================================
    if bedrock_client:
        llm_result = llm_intent_helper(
            message=message,
            fsm_nodes=FSM_CANDIDATE_NODE_IDS,
            bedrock_client=bedrock_client,
        )
        print("🧠 LLM INTENT AGENT:", llm_result)
        if (
            llm_result.get("node_id")
            and llm_result.get("confidence", 0.0) >= 0.8
            and llm_result["node_id"] != session.get("node_id")
        ):
            print("🧠 INSIDE ORCHESTRATOR AGENT", llm_result)
            reset_fallback(
                session=session,
                user_id=user_id,
                current_node_id=llm_result["node_id"],
                conversation_id=conversation_id,
            )
            return route_to_node(
                llm_result["node_id"],
                user_id,
                conversation_id,
                session,
                get_language_from_locale(locale),
                bedrock_client,
                intent=f"{llm_result['node_id'].upper()}",
            )

    # =====================================================
    # ✅ LLM ORCHESTRATOR (FREE FLOW)
    # =====================================================
    print("✅ ENTERING LLM ORCHESTRATOR")

    metadata = build_router_metadata()
    decision = llm_route_intent(message, metadata, bedrock_client)

    if decision["type"] == "FSM_ACTION":
        fsm_node = get_node(decision["id"])
        if match_fsm(message, fsm_node):
            reset_fallback(session, user_id, current_node_id, conversation_id)
            return route_to_node(
                decision["id"],
                user_id,
                conversation_id,
                session,
                get_language_from_locale(locale),
                bedrock_client,
                intent=f"{decision['id'].upper()}",
            )

    # -----------------------------------------------------
    # Excel
    # -----------------------------------------------------
    for row in load_excel_kb():
        if match_excel(message, row):
            reset_fallback(session, user_id, current_node_id, conversation_id)
            return render_excel_only(row, 1.0, detected_language, intent=f"EXCEL_{row.get('id', current_node_id).upper()}")

    # -----------------------------------------------------
    # FAQ
    # -----------------------------------------------------
    for faq in FAQS.values():
        if match_faq(message, faq):
            reset_fallback(session, user_id, current_node_id, conversation_id)
            return render_faq_only(faq, detected_language, intent=f"FAQ_{faq.get('id', current_node_id).upper()}")

    # -----------------------------------------------------
    # Fallback
    # -----------------------------------------------------
    return handle_fallback(
        session, user_id, conversation_id, current_node_id, detected_language, intent=f"FALLBACK_{current_node_id.upper()}"
    )
