# app/orchestrator.py
import os
from strands import Agent
from strands.models import BedrockModel

from app.agents.fitness import fitness_agent
from app.agents.small_talk import small_talk_agent
from app.agents.rag import rag_agent
from app.agents.escalation import escalation_agent

MODEL_ID = os.getenv("MODEL_ID", "anthropic.claude-sonnet-4-20250514-v1:0")
REGION = os.getenv("AWS_REGION", "us-east-1")

orchestrator = Agent(
    model=BedrockModel(model_id=MODEL_ID, region_name=REGION),
    system_prompt=(
        "You are the orchestrator agent. "
        "Choose the best specialist agent for the user request. "
        "Use fitness for workout/health, small_talk for greetings, "
        "rag for company knowledge, escalation for human handoff."
    ),
    tools=[fitness_agent, small_talk_agent, rag_agent, escalation_agent],
)