import json
from config.settings import MODEL_ID


def llm_is_relevant(user_message: str, candidate_text: str, bedrock_client) -> bool:
    """
    LLM-based relevance validator.
    Returns True if the candidate DIRECTLY answers the user's question.
    """

    if not bedrock_client or not candidate_text:
        return False

    prompt = f"""
You are a relevance evaluator for a healthcare chatbot.

Rules:
- Respond ONLY with YES or NO
- Do NOT explain
- Do NOT generate answers
- If unsure, respond NO

User question:
"{user_message}"

Candidate content:
"{candidate_text}"
"""

    response = bedrock_client.invoke_model(
        modelId="anthropic.claude-3-haiku-20240307-v1:0",
        body=json.dumps(
            {
                "anthropic_version": "bedrock-2023-05-31",
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.0,
                "max_tokens": 5,
            }
        ),
        accept="application/json",
        contentType="application/json",
    )

    text = json.loads(response["body"].read())["content"][0]["text"].strip()
    return text == "YES"


def generate_excel_rewrite(source_text: str, bedrock_client) -> str:
    """
    ✅ Rewrites Excel KB content into a clear, structured, chat‑friendly format
    ✅ Uses bullets, headings, and short lines
    ✅ Does NOT add any new information
    """

    body = {
        "anthropic_version": "bedrock-2023-05-31",
        "system": (
            "You are a formatter for Optum AARP knowledge content.\n\n"
            "STRICT RULES:\n"
            "- Do NOT add headings or titles\n"
            "- Do NOT ask questions\n"
            "- Do NOT add notes, tips, or explanations\n"
            "- Do NOT add new structure\n"
            "- Do NOT rephrase into conversational language\n"
            "- Do NOT infer or summarize\n\n"
            "OUTPUT RULES:\n"
            "- Rewrite ONLY the provided content\n"
            "- Use plain bullet points only\n"
            "- Each bullet must represent a fact already stated\n"
            "- Preserve original meaning exactly\n"
            "- End with a complete sentence\n"
        ),
        "messages": [{"role": "user", "content": source_text}],
        "max_tokens": 220,
        "temperature": 0.0,
    }

    response = bedrock_client.invoke_model(
        modelId=MODEL_ID,
        body=json.dumps(body),
        accept="application/json",
        contentType="application/json",
    )

    return json.loads(response["body"].read())["content"][0]["text"].strip()
