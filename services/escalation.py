from utils.time_utils import within_business_hours

def handle_escalation() -> dict:
    if within_business_hours():
        return {
            "message": "I’ll connect you to an advocate now.",
            "end_session": False
        }

    return {
        "message": "We’re currently outside business hours. Please try again later.",
        "end_session": False
    }
