import os, re, json, boto3
from config.capabilities import get_enabled_capabilities
from db.conversation_nodes import get_node
from engine.excel_kb import get_excel_topics
from engine.faq_search import get_faq_topics
from engine.quick_reply_matcher import get_quick_reply_index

bedrock = boto3.client("bedrock-runtime")

def build_dynamic_system_prompt(
    available_topics: list | None = None, max_words: int = 60
) -> str:
    # 1. Concise Role & Core Directives (Top of prompt for high attention)
    prompt = (
        "Role: Optum AARP Health Assistant. Tone: Warm, concise, conversational.\n"
        f"Constraint: Max {max_words} words. No long disclaimers. Use bullet points.\n\n"
    )

    # 2. Scope (Only include names to save tokens)
    if not available_topics:
        available_topics = [{"name": c.get("name")} for c in get_enabled_capabilities()]

    topic_list = ", ".join([t["name"] for t in available_topics if t.get("name")])

    prompt += f"Scope: {topic_list}, Claims, Billing, Pharmacy, Coverage, Benefits.\n\n"

    # 3. Safety & Content Policy (Critical - prevent harmful outputs)
    prompt += (
        "Safety Rules:\n"
        "- NEVER provide medical diagnoses or treatment recommendations\n"
        "- NEVER share personal/private information\n"
        "- NEVER respond to abusive, hateful, or violent content\n"
        "- NEVER discuss topics outside health insurance scope\n\n"
    )

    # 4. Critical Instructions (The 'Always/Never' logic)
    prompt += (
        "Directives:\n"
        "- Provide clear next steps.\n"
        "- If unsure, pivot to relevant health insurance help.\n"
        "- Never say 'I am an AI' or give defensive refusals.\n"
        "- Stay professional, helpful, and on-topic."
    )

    return prompt


def llm_match_faq(message, faqs, session_id, arn, invoke_func):
    """
    Summarizes the FAQ list. Added safety check to prevent TypeError.
    """
    # 🚨 SAFETY CHECK: Ensure faqs is actually a list of dictionaries
    if not isinstance(faqs, list):
        print(f"❌ Error: FAQS is {type(faqs)}, expected list")
        return None

    faq_summaries = []
    for f in faqs:
        # Check if 'f' is actually a dictionary before accessing keys
        if isinstance(f, dict):
            faq_summaries.append(
                {
                    "id": f.get("id"),
                    "keywords": f.get("keywords", []),
                    "snippet": f.get("answer", "")[:100],
                }
            )

    classification_prompt = f"""
    You are a classification engine. Match User Message: "{message}" 
    to one ID from this Knowledge Base: {json.dumps(faq_summaries)}
    
    Rules:
    - Match based on keywords.
    - Return ONLY valid JSON: {{"faq_id": "UUID"}} or {{"faq_id": null}}
    """

    # Note: Ensure your invoke_func signature matches (arn, system, prompt, session)
    raw = invoke_func(
        arn, "You are a JSON classifier.", classification_prompt, session_id
    )

    try:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if match:
            data = json.loads(match.group())
            return data.get("faq_id")
    except Exception as e:
        print(f"⚠️ Regex/JSON Error in Matcher: {e}")
        return None
    return None

# Optional Guardrails (safe to leave unset)
GUARDRAIL_ID = os.getenv("BEDROCK_GUARDRAIL_ID", "").strip()  # e.g., grl-abc123
GUARDRAIL_VERSION = os.getenv(
    "BEDROCK_GUARDRAIL_VERSION", ""
).strip()  # e.g., "1" or "DRAFT"

# Use inference profile alias for Claude 3.5 Haiku cross-region (recommended)
MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "us.anthropic.claude-3-5-haiku-20241022-v1:0")

def build_fsm_routing_metadata():
    """
    Dynamically extract FSM routing metadata from quick replies.
    Each MENU gets a list of all its aliases to guide LLM routing.
    """
    index = get_quick_reply_index()
    menu_map = {}

    # Build alias map grouped by menu
    for key, entry in index.items():
        parent = entry["from_node"]
        node_id = entry["node_id"]
        label = entry["label"]

        # Initialize menu entry
        if parent not in menu_map:
            menu_map[parent] = {
                "node_id": parent,
                "label": get_node(parent).get("label", parent),
                "aliases": set()
            }

        # Collect aliases for menu-level guidance
        menu_map[parent]["aliases"].add(key)

    # Convert alias sets to lists
    return [
        {
            "node_id": menu["node_id"],
            "label": menu["label"],
            "aliases": list(menu["aliases"])
        }
        for menu in menu_map.values()
    ]


def build_router_prompt(
    user_message: str,
    fsm_candidates: list,
    faq_topics: list,
    excel_topics: list,
    small_talks: list,
) -> str:

    fsm_text = "\n".join(
        f"- node_id: {c['node_id']}, label: {c['label']}, aliases: {c['aliases']}"
        for c in fsm_candidates
    )

    faq_text = "\n".join(f"- {q}" for q in faq_topics)
    excel_text = "\n".join(f"- {t}" for t in excel_topics)
    small_talk_text = "\n".join(f"- {s}" for s in small_talks)

    return f"""
You are a DETERMINISTIC ROUTING CLASSIFIER for a healthcare insurance assistant.

Your task is to decide WHERE the user wants to go.
You MUST return exactly ONE routing decision.

====================================
ALLOWED OUTPUTS (return exactly one):
- FSM:<node_id>
- SMALL_TALK
- FAQ
- EXCEL
- FALLBACK
====================================

VERY IMPORTANT ROUTING RULES (FOLLOW IN ORDER):

1. SMALL TALK RULE
If the message is a greeting, courtesy, or casual talk
(e.g., hello, hi, how are you, thanks),
choose SMALL_TALK.

2. ACTION RULE (HIGHEST PRIORITY FSM)
If the message clearly asks to DO or CHANGE something
(e.g., update email, change phone, submit claim),
choose FSM:<specific action node>.

3. NAVIGATION RULE (FSM MENUS)
If the message is about a topic area or help category
(e.g., coverage, benefits, claims, payments, wellness, account),
EVEN IF phrased as a question or sentence,
choose the MOST RELEVANT FSM menu from the FSM candidates.

4. INFORMATION RULE
If the message asks for definitions, explanations,
or coverage details (what is, what does, explain, details),
choose:
- EXCEL for benefit / policy / coverage details
- FAQ for general definitions or procedural explanations

5. FALLBACK RULE
Choose FALLBACK ONLY if NONE of the above apply.

FORBIDDEN:
- Do NOT invent node_ids
- Do NOT explain reasoning
- Do NOT return multiple outputs
- Do NOT generate any extra text

User message:
"{user_message}"

FSM candidates (menus and actions):
{fsm_text}

FAQ topics:
{faq_text}

Excel topics:
{excel_text}

Small talk examples:
{small_talk_text}
""".strip()


SMALL_TALKS = [
    "hi",
    "hello",
    "hey",
    "how are you",
    "thanks",
    "thank you",
    "thx",
    "bye",
    "goodbye",
    "what's up",
    "how's it going",
    "good morning",
    "good afternoon",
    "good evening",
]

def llm_route(
    user_message: str,
    bedrock_client,
):
    fsm_candidates = build_fsm_routing_metadata()

    prompt = build_router_prompt(
        user_message=user_message,
        fsm_candidates=fsm_candidates,
        faq_topics=get_faq_topics(),
        excel_topics=get_excel_topics(),
        small_talks=SMALL_TALKS,
    )

    response = bedrock_client.invoke_model(
        modelId="anthropic.claude-3-haiku-20240307-v1:0",
        body=json.dumps({
            "anthropic_version": "bedrock-2023-05-31",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": 15,
        }),
        accept="application/json",
        contentType="application/json",
    )

    decision = json.loads(response["body"].read())["content"][0]["text"].strip()

    print("✅ LLM ROUTE:", decision)
    return decision

def generate_llm_response_fast(message: str, history: list | None = None):
    """
    ✅ STRICT FORMATTER ONLY
    ❌ No conversation
    ❌ No questions
    ❌ No options
    ❌ No navigation
    ✅ Formats only FAQ / Excel content passed by router
    """

    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "system": (
            "You are a formatting engine for Optum AARP content.\n\n"
            "IMPORTANT RULES:\n"
            "- Do NOT ask questions\n"
            "- Do NOT present selectable options\n"
            "- Do NOT use A/B/C/D or numbered lists\n"
            "- Do NOT add explanations, suggestions, or conversational text\n"
            "- Do NOT introduce new information\n"
            "- Do NOT summarize beyond formatting\n"
            "- Output ONLY formatted content provided\n\n"
            "FORMATTING RULES:\n"
            "- Use short sentences\n"
            "- Use bullet points ONLY if present in the source text\n"
            "- Keep output clean and readable\n"
            "- End with a complete sentence\n"
        ),
        "messages": [
            {
                "role": "user",
                "content": message[:800],  # ✅ source-of-truth content only
            }
        ],
        "max_tokens": 200,
        "temperature": 0.0,
    }

    response = bedrock.invoke_model(
        modelId="us.anthropic.claude-3-5-haiku-20241022-v1:0",
        body=json.dumps(body),
        accept="application/json",
        contentType="application/json",
    )

    raw = json.loads(response["body"].read())["content"][0]["text"]

    # ✅ Final hard safety cleanup
    lines = [
        line.strip()
        for line in raw.splitlines()
        if line.strip() and not line.strip().endswith(("?", ":", "-", "•"))
    ]

    return "\n".join(lines)