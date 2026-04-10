# engine/analytics.py
import boto3
import time
import statistics
from collections import defaultdict

class AnalyticsCollector:
    def __init__(self):
        self.data = defaultdict(list)
        self.counters = defaultdict(int)

    def log_event(self, event_type: str, payload: dict):
        payload["timestamp"] = int(time.time())
        self.data[event_type].append(payload)
        self.counters[event_type] += 1

    def get_summary(self):
        summary = {}

        # Conversations
        conversations = self.data["conversation"]
        summary["total_conversations"] = len(conversations)

        # AgentCore performance
        runtimes = [e["latency"] for e in self.data["agentcore"] if "latency" in e]

        summary["agent_invocations"] = len(runtimes)
        summary["agent_avg_latency"] = round(statistics.mean(runtimes), 2) if runtimes else 0
        summary["agent_p95_latency"] = (
            sorted(runtimes)[int(len(runtimes) * 0.95)]
            if runtimes else 0
        )

        # Escalations
        summary["escalations"] = self.counters.get("escalation", 0)

        return summary


analytics = AnalyticsCollector()

cloudwatch = boto3.client("cloudwatch")

CLOUDWATCH_NAMESPACE = "AgentCoreAnalytics"


def push_metric(name: str, value: float, unit: str = "Count"):
    try:
        cloudwatch.put_metric_data(
            Namespace=CLOUDWATCH_NAMESPACE,
            MetricData=[
                {
                    "MetricName": name,
                    "Value": value,
                    "Unit": unit
                }
            ]
        )
    except Exception as e:
        print("CloudWatch metric error:", str(e))