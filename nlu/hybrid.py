# nlu/hybrid.py

import json
from nlu.deterministic import detect_deterministic
from db.prompts import get_prompt
from services.agentcore import invoke_agent_runtime
from config.settings import AGENT_RUNTIME_ARN


def detect_intents(text: str) -> list[str]:
    intents = detect_deterministic(text)
    if intents:
        return intents

    prompt = get_prompt("NLU_CLASSIFIER")

    response = invoke_agent_runtime(
        agent_runtime_arn=AGENT_RUNTIME_ARN,
        prompt=prompt,
        user_message=text
    )

    try:
        parsed = json.loads(response)
        return parsed if isinstance(parsed, list) else []
    except Exception:
        return []
