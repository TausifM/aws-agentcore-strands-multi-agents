"""
Dynamic Capability Configuration for Optum Health Insurance Assistant
Define what the assistant CAN and CANNOT do
"""

# ⚡ PERFORMANCE SETTINGS - Optimized for helpful, concise responses
PERFORMANCE_CONFIG = {
    "max_response_words": 80,        # Concise but complete responses (reduced from 100)
    "max_tokens": 150,               # Reduced from 200 for faster generation
    "max_history_turns": 3,          # Last 3 conversation turns for context
    "enable_streaming": True,        # Always use streaming for best latency
    "cache_ttl_seconds": 3600        # How long to cache responses
}

# 🔥 CORE CAPABILITIES - Aligned with DynamoDB Topic Routing
AVAILABLE_CAPABILITIES = [
    {
        "name": "Coverage & Benefits",
        "desc": "Plan details, covered services, formulary, deductibles, prescriptions",
        "keywords": [
            # General coverage
            "coverage", "covered", "what is covered", "what’s covered",
            "coverage benefits", "coverage and benefits",
            "plan coverage", "plan details", "plan benefits",

            # Benefits
            "benefits", "member benefits", "health benefits",
            "insurance benefits", "medical benefits",

            # Deductibles / limits
            "deductible", "deductibles",
            "out of pocket", "out-of-pocket", "out of pocket max",
            "copay", "copayment", "coinsurance",

            # Prescriptions
            "prescription", "prescriptions", "rx",
            "drug coverage", "medication coverage",
            "formulary", "drug list",
            "pharmacy", "pharmacies",
            "refill", "refills"
        ],
        "node": "CB_MENU",
        "enabled": True
    },

    {
        "name": "Claims & Reimbursements",
        "desc": "Claim status, EOB questions, filing claims, reimbursements",
        "keywords": [
            # Claims
            "claim", "claims", "file a claim",
            "claim status", "check claim", "track claim",
            "claim processing",

            # Reimbursements
            "reimbursement", "reimbursements",
            "get reimbursed", "repayment",

            # EOB
            "eob", "explanation of benefits",
            "benefit explanation",

            # Denials & appeals
            "denial", "denied claim", "claim denied",
            "appeal", "appeals", "appeal a claim",
            "claim dispute", "dispute a claim"
        ],
        "node": "CR_MENU",
        "enabled": True
    },
    {
        "name": "Health & Wellness",
        "desc": "Wellness incentives, fitness programs, preventive care",
        "keywords": [
            "health", "wellness",
            "health and wellness",
            "wellness program", "wellness programs",

            # Fitness
            "fitness", "gym", "gym membership",
            "exercise program", "fitness benefit",

            # Preventive
            "preventive care", "preventative care",
            "annual checkup", "routine checkup",
            "screening", "vaccination", "immunization"
        ],
        "node": "HW_MENU",
        "enabled": True
    },

    {
        "name": "Premium Payments",
        "desc": "Payment methods, billing statements, premium questions",
        "keywords": [
            # Payments
            "payment", "payments", "pay",
            "make a payment", "pay bill",
            "premium", "monthly premium",

            # Billing
            "bill", "billing", "billing info",
            "billing statement", "billing statements",
            "statement", "statements",
            "monthly bill",

            # EFT / Auto‑pay
            "eft", "electronic funds transfer",
            "auto pay", "autopay",
            "automatic payment", "recurring payment",

            # History
            "billing history", "payment history",
            "past payments"
        ],
        "node": "PP_MENU",
        "enabled": True
    },

    {
        "name": "Account Profile Settings",
        "desc": "Login help, ID card access, personal information updates",
        "keywords": [
            # Account
            "account", "my account",
            "account settings", "profile", "profile settings",

            # Login
            "login", "log in", "sign in",
            "password", "forgot password",
            "username",

            # Registration
            "register", "sign up", "create account",

            # ID card
            "id card", "member id", "member card",
            "insurance card", "digital id card",

            # Personal info
            "update info", "change address",
            "personal information"
        ],
        "node": "AP_MENU",
        "enabled": True
    },

    {
        "name": "Website Support",
        "desc": "Technical support for using the Optum website",
        "keywords": [
            # General support
            "website", "site", "portal",
            "website support", "technical support",

            # Errors / access
            "can't access", "cannot access",
            "website problem", "site issue",
            "error", "not working",

            # Performance
            "page not loading", "slow website",
            "broken page", "link not working",

            # Help
            "help", "need help", "support"
        ],
        "node": "WS_WEBSITE_SUPPORT",
        "enabled": True
    }
]
# 🚫 PROHIBITED TOPICS - What the assistant should NEVER discuss
PROHIBITED_TOPICS = [
    {
        "category": "Banking & Finance",
        "keywords": [
            "checking account", "savings account", "bank", "credit union",
            "deposit", "withdraw", "hsa", "health savings account", "fsa",
            "flexible spending", "account opening", "routing number"
        ],
        "redirect": "I’m specialized in health insurance. For banking questions, please contact your financial institution."
    },
    {
        "category": "Investment & Trading",
        "keywords": [
            "share market", "shares", "stock", "stocks", "investment",
            "cryptocurrency", "crypto", "forex", "trading", "portfolio",
            "nse", "bse", "mutual fund", "ipo"
        ],
        "redirect": "I focus on health insurance coverage. For investment or share market questions, please consult a financial advisor."
    },
    {
        "category": "Loans & Credit",
        "keywords": [
            "loan", "mortgage", "credit card", "apr", "interest rate", "financing"
        ],
        "redirect": "I specialize in health insurance benefits. For loan information, contact your lender."
    },
    {
        "category": "Medical Advice",
        "keywords": [
            "diagnose", "treatment plan", "medical opinion", "prescription recommendation"
        ],
        "redirect": "I cannot provide medical advice. Please consult your healthcare provider for medical questions."
    }
]

# 🔗 EXTERNAL RESOURCES - Links you can reference
OFFICIAL_RESOURCES = {
    "member_portal": "https://www.optum.com",
    "register_account": "https://member.optum.com/register",
    "optumrx_pharmacy": "https://www.optumrx.com",
    "find_provider": "https://www.optum.com/find-a-doctor",
    "customer_service": "1-800-XXX-XXXX"
}


def get_enabled_capabilities():
    """Returns only enabled capabilities"""
    return [c for c in AVAILABLE_CAPABILITIES if c.get("enabled", True)]


def get_capability_summary():
    """Returns formatted summary of capabilities"""
    enabled = get_enabled_capabilities()
    return "\n".join([f"• {c['name']}: {c['desc']}" for c in enabled])


def is_prohibited_topic(message: str) -> dict | None:
    """
    Check if message contains prohibited topics
    Returns: dict with category and redirect message, or None
    """
    msg_lower = message.lower()
    
    for prohibited in PROHIBITED_TOPICS:
        matches = sum(1 for keyword in prohibited["keywords"] if keyword in msg_lower)
        if matches >= 2:  # Need 2+ keywords to trigger
            return {
                "category": prohibited["category"],
                "redirect": prohibited["redirect"]
            }
    
    return None
