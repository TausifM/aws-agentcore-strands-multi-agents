import json

def emit_metric(name, value=1):
    print(json.dumps({
        "_aws": {
            "CloudWatchMetrics": [{
                "Namespace": "AgentCoreChatbot",
                "Metrics": [{"Name": name, "Unit": "Count"}]
            }]
        },
        name: value
    }))
