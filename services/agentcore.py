import boto3
import json
import uuid

client = boto3.client("bedrock-agentcore")

def invoke_agent_runtime(
    agent_runtime_arn: str,
    prompt: str,
    user_message: str,
    session_id: str | None = None
) -> str:
    """
    Invoke Bedrock AgentCore runtime.
    This does NOT control flow, only generates text.
    """

    runtime_session_id = session_id or str(uuid.uuid4())

    payload = {
        "prompt": f"{prompt}\n\nUser: {user_message}"
    }

    response = client.invoke_agent_runtime(
        agentRuntimeArn=agent_runtime_arn,
        runtimeSessionId=runtime_session_id,
        payload=json.dumps(payload)
    )

    return response["response"].read().decode("utf-8").strip()
