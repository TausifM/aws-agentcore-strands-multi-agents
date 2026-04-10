import boto3
from config.settings import PROMPT_ENV

table = boto3.resource("dynamodb").Table("PromptTemplates")

PROMPT_CACHE = {}

def get_prompt(intent: str) -> str:
    if intent in PROMPT_CACHE:
        return PROMPT_CACHE[intent]

    resp = table.get_item(
        Key={"intent": intent, "env": PROMPT_ENV}
    )

    prompt = resp["Item"]["prompt_text"]
    PROMPT_CACHE[intent] = prompt
    return prompt
