import boto3
import json
import uuid
from botocore.config import Config

# Configure aggressive timeouts and connection pooling for lower latency
boto_config = Config(
    connect_timeout=1,  # 🔥 Reduced from 2 seconds
    read_timeout=25,    # 🔥 Reduced from 30 seconds
    retries={'max_attempts': 1, 'mode': 'standard'},  # 🔥 Reduced from 2 retries
    max_pool_connections=100  # 🔥 Increased from 50 for better throughput
)

# Client for General Agent logic
client = boto3.client("bedrock-agentcore", config=boto_config)

# Client for Direct FAQ/External Sources logic
runtime_client = boto3.client("bedrock-agent-runtime", region_name="us-east-1", config=boto_config)

# Bedrock runtime for streaming
bedrock_runtime = boto3.client("bedrock-runtime", region_name="us-east-1", config=boto_config)


def get_bedrock_client():
    """Get bedrock runtime client for LLM operations"""
    return bedrock_runtime


# def invoke_agent_runtime(
#     agent_runtime_arn: str,
#     prompt: str,
#     user_message: str,
#     session_id: str | None = None
# ) -> str:
#     runtime_session_id = session_id or str(uuid.uuid4())
#     payload = {"prompt": f"{prompt}\n\nUser: {user_message}"}

#     response = client.invoke_agent_runtime(
#         agentRuntimeArn=agent_runtime_arn,
#         runtimeSessionId=runtime_session_id,
#         payload=json.dumps(payload)
#     )
#     return response["response"].read().decode("utf-8").strip()
def invoke_agent_runtime(
    agent_runtime_arn: str,
    prompt: str,
    user_message: str,
    session_id: str | None = None,
    history: list | None = None
) -> str:

    runtime_session_id = session_id or str(uuid.uuid4())

    # 🔥 OPTIMIZATION: Aggressive limits for ultra-fast processing
    MAX_HISTORY_TURNS = 1  # Reduced from 2 for speed
    MAX_FAQ_CHARS = 400    # Reduced from 600
    MAX_PROMPT_CHARS = 2000  # Reduced from 3000

    # --------- Build Memory Block Safely ----------
    memory_block = ""
    if history:
        trimmed = history[-MAX_HISTORY_TURNS:]
        lines = []
        for entry in trimmed:
            role = "U" if entry["role"] == "user" else "A"  # Shorter labels
            content = entry["content"][:300]  # Reduced from 400
            lines.append(f"{role}: {content}")
        memory_block = "\n".join(lines)

    # --------- Limit Prompt Size ----------
    safe_prompt = prompt[:MAX_FAQ_CHARS]

    # 🔥 OPTIMIZATION: Ultra-compressed prompt format
    full_prompt = f"{safe_prompt}\n\n{memory_block}\n\nUser: {user_message}" if memory_block else f"{safe_prompt}\n\nUser: {user_message}"

    # Final hard cap
    if len(full_prompt) > MAX_PROMPT_CHARS:
        full_prompt = full_prompt[:MAX_PROMPT_CHARS]

    payload = {"prompt": full_prompt}

    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=agent_runtime_arn,
            runtimeSessionId=runtime_session_id,
            payload=json.dumps(payload)
        )

        return response["response"].read().decode("utf-8").strip()

    except Exception as e:
        print("🚨 Bedrock Runtime Failure")
        print("Prompt length:", len(full_prompt))
        print("Error:", str(e))
        raise


def invoke_agent_runtime_streaming(
    model_id: str,
    prompt: str,
    user_message: str,
    history: list | None = None,
    max_tokens: int = 150 
) -> str:
    # 🚀 Use the 3.5 Haiku ID for 2x speed over 3.0
    FAST_MODEL_ID = "us.anthropic.claude-3-5-haiku-20241022-v1:0"

    messages = []
    # ⚡ OPTIMIZED HISTORY: Only get the last Assistant response to provide context
    if history:
        last_turn = history[-1]
        if last_turn["role"] == "assistant":
            # We need a User message before an Assistant message
            messages.append({"role": "user", "content": "Continue context."}) 
            messages.append({"role": "assistant", "content": last_turn["content"][:150]})

    # Always end with the current User message
    messages.append({"role": "user", "content": user_message[:500]})

    request_body = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": max_tokens,
        "system": prompt[:400], 
        "messages": messages,
        "temperature": 0,       # ⚡ 0 is significantly faster than 0.3
        "stop_sequences": ["\n\nHuman:", "\n\nAssistant:"] 
    }
    
    try:
        response = bedrock_runtime.invoke_model_with_response_stream(
            modelId=FAST_MODEL_ID, 
            body=json.dumps(request_body)
        )
        
        full_response = ""
        # ⚡ FAST ITERATION: Accessing the stream directly
        for event in response.get('body'):
            chunk = json.loads(event['chunk']['bytes'])
            if chunk['type'] == 'content_block_delta':
                full_response += chunk['delta']['text']
            elif chunk['type'] == 'message_stop': # ⚡ Exit loop early as soon as model finishes
                break
        
        return full_response.strip()
        
    except Exception as e:
        print(f"🚨 Speed Error: {e}")
        raise

def invoke_faq_direct(user_message: str, scraped_text: str) -> str:
    """
    Uses the 'External Sources' feature to answer questions 
    directly from scraped URL text without a Vector DB.
    """
    model_arn = "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0"
    
    response = runtime_client.retrieve_and_generate(
        input={'text': user_message},
        retrieveAndGenerateConfiguration={
            'type': 'EXTERNAL_SOURCES',
            'externalSourcesConfiguration': {
                'modelArn': model_arn,
                'sources': [
                    {
                        "sourceType": "INLINE",
                        "inlineSource": {
                            "text": scraped_text
                        }
                    }
                ]
            }
        }
    )
    
    return response['output']['text']

# def invoke_faq_direct(user_message: str, scraped_text: str) -> str:
#     model_arn = "arn:aws:bedrock:us-east-1::foundation-model/anthropic.claude-3-haiku-20240307-v1:0"
    
#     response = runtime_client.retrieve_and_generate(
#         input={'text': user_message},
#         retrieveAndGenerateConfiguration={
#             'type': 'EXTERNAL_SOURCES',
#             'externalSourcesConfiguration': {
#                 'modelArn': model_arn,
#                 'sources':
#             }
#         }
#     )
#     # Corrected return path
#     return response['output'].strip() 