import os

PROMPT_ENV = os.environ.get("PROMPT_ENV", "prod")
AGENT_RUNTIME_ARN = os.environ["AGENT_RUNTIME_ARN"]
MAX_FALLBACKS = 2
TIMEZONE = "America/New_York"
MODEL_ID = "anthropic.claude-3-haiku-20240307-v1:0"