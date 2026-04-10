import re

# -------------------------
# AGENT / ESCALATION
# -------------------------
AGENT_PATTERN = re.compile(
    r"""
    \b(
        help|
        complain|
        (advocate|agent|associate|representative|human|
         manager|someone|supervisor|person|rep|
         customer\s+service)
    )\b
    """,
    re.IGNORECASE | re.VERBOSE
)

# -------------------------
# GREETING / SMALL TALK
# -------------------------
GREETING_PATTERN = re.compile(
    r"""
    ^\s*(
        hi|hello|howdy|hey|hai|hola|hiya|
        aloha|bonjour|yo|
        gday|g['’]day|
        greetings|
        good\s+(morning|afternoon|evening)|
        (nice|good|pleased)\s+to\s+(meet|see)
    )\b
    """,
    re.IGNORECASE | re.VERBOSE
)


# -------------------------
# HOW ARE YOU / CHIT CHAT
# -------------------------
CHITCHAT_PATTERN = re.compile(
    r"""
    \b(
        how\s+are\s+you|
        how\s+you\s+doing|
        how['’]s\s+it\s+going
    )\b
    """,
    re.IGNORECASE | re.VERBOSE
)

# -------------------------
# GO BACK / NAVIGATION
# -------------------------
NAVIGATION_PATTERN = re.compile(
    r"""
    \b(
        back|
        go\s+back|
        previous|
        start\s+over|
        start\s+again|
        menu|
        main\s+menu|
        home
    )\b
    """,
    re.IGNORECASE | re.VERBOSE
)

# -------------------------
# BOT IDENTITY
# -------------------------
BOT_IDENTITY_PATTERN = re.compile(
    r"""
    \b(
        are\s+you\s+real|
        are\s+you\s+a\s+real\s+person|
        are\s+you\s+human
    )\b
    """,
    re.IGNORECASE | re.VERBOSE
)

# -------------------------
# THANKS
# -------------------------
THANKS_PATTERN = re.compile(
    r"""
    \b(
        thanks|
        thank\s+you
    )\b
    """,
    re.IGNORECASE | re.VERBOSE
)

# -------------------------
# GOODBYE
# -------------------------
GOODBYE_PATTERN = re.compile(
    r"""
    \b(
        bye|
        farewell|
        goodbye|good\s+bye|
        adios|
        see\s+you|see\s+ya|
        later|
        g2g|
        got\s+to\s+go|
        ttyl|
        ttfn|
        so\s+long|
        peace
    )\b
    """,
    re.IGNORECASE | re.VERBOSE
)

BOT_ABUSE_PATTERN = re.compile(
    r"""
    \b(
        (i\s+)?hate\s+(you|bots?)|
        you\s+suck|
        you['’]re\s+stupid|
        this\s+is\s+ridiculous
    )\b
     """,
    re.IGNORECASE | re.VERBOSE
)