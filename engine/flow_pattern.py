import re
from typing import Optional
from utils.normalize import normalize, looks_like_sentence

ACTION_PATTERN_REGISTRY = [
    {
        "node_id": "ACCT_PHONE_EMAIL",
        "pattern": re.compile(
            r"""
            \b(
                (update|change)\s+(my\s+)?(email|e-mail|phone|phone\s+number) |
                (email|e-mail|phone|phone\s+number)\s+(update|change)
            )\b
            """,
            re.IGNORECASE | re.VERBOSE,
        ),
    },
    {
        "node_id": "ACCT_PLAN_CHANGE",
        "pattern": re.compile(
            r"""
            \b(
                (change|cancel)\s+(my\s+)?plan |
                plan\s+(change|cancel) |
                cancel\s+(my\s+)?coverage |
                stop\s+(my\s+)?plan
            )\b
            """,
            re.IGNORECASE | re.VERBOSE,
        ),
    },
    {
        "node_id": "ACCT_COMMS_PREF",
        "pattern": re.compile(
            r"""
        \b(
            communication\s+preferences |
            contact\s+preferences |
            notification\s+preferences 
        )\b
        """,
            re.IGNORECASE | re.VERBOSE,
        ),
    },
    # ✅ Future actions go here
    # {
    #   "node_id": "SOME_OTHER_ACTION",
    #   "pattern": re.compile(r"...", re.IGNORECASE | re.VERBOSE),
    # },
]

def resolve_action_from_patterns(message: str) -> Optional[str]:
    msg = normalize(message)

    for entry in ACTION_PATTERN_REGISTRY:
        pattern = entry["pattern"]
        if pattern.search(msg):
            return entry["node_id"]

    return None



# def resolve_action_from_patterns(message: str) -> str | None:
#     """
#     Resolves FSM ACTION nodes using registered regex patterns.
#     Returns node_id if matched, else None.
#     """
#     msg = message.lower()

#     for entry in ACTION_PATTERN_REGISTRY:
#         if entry["pattern"].search(msg):
#             return entry["node_id"]

#     return None
