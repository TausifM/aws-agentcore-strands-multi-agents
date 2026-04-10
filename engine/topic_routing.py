from utils.normalize import normalize
from difflib import get_close_matches

# 🔥 DYNAMIC TOPIC ROUTING - Generated from capabilities.py
def load_topic_routing():
    """Load topic routing dynamically from capabilities configuration"""
    from config.capabilities import get_enabled_capabilities
    
    routing = {}
    for cap in get_enabled_capabilities():
        cap_name = cap.get("name", "")
        if not cap_name:
            continue
        topic_key = cap_name.lower().replace(" & ", "_").replace(" ", "_")
        routing[topic_key] = {
            "aliases": cap.get("keywords", []),
            "node": cap.get("node", "")
        }
    return routing

# Lazy load on first access
_TOPIC_ROUTING_CACHE = None

def get_topic_routing():
    """Get cached topic routing or load fresh"""
    global _TOPIC_ROUTING_CACHE
    if _TOPIC_ROUTING_CACHE is None:
        _TOPIC_ROUTING_CACHE = load_topic_routing()
    return _TOPIC_ROUTING_CACHE


def detect_topic_node(text: str) -> str | None:
    """
    Detect a single clear topic and return its node.
    Checks multi-word phrases FIRST, then single words.
    """
    TOPIC_ROUTING = get_topic_routing()
    normalized_text = normalize(text)
    words = normalized_text.split()

    # STEP 1: Check for exact multi-word phrase matches first
    for cfg in TOPIC_ROUTING.values():
        for alias in cfg["aliases"]:
            normalized_alias = normalize(alias)
            # Multi-word phrase match (e.g., "payment history", "coverage benefits")
            if " " in normalized_alias and normalized_alias == normalized_text:
                return cfg["node"]
    
    # STEP 2: Check for phrase contained within the text
    for cfg in TOPIC_ROUTING.values():
        for alias in cfg["aliases"]:
            normalized_alias = normalize(alias)
            if " " in normalized_alias and normalized_alias in normalized_text:
                return cfg["node"]

    # STEP 3: Check for single word matches (fallback)
    for cfg in TOPIC_ROUTING.values():
        for alias in cfg["aliases"]:
            normalized_alias = normalize(alias)
            if " " not in normalized_alias and normalized_alias in words:
                return cfg["node"]

    return None


def detect_topic_domains(text: str) -> list[str]:
    """
    Detect multiple matching domains (ambiguity).
    Used ONLY for suggestions.
    """
    TOPIC_ROUTING = get_topic_routing()
    words = normalize(text).split()
    matches = []

    for domain, cfg in TOPIC_ROUTING.items():
        if any(normalize(a) in words for a in cfg["aliases"]):
            matches.append(domain)

    unique = list(set(matches))
    return unique if len(unique) > 1 else []

# def detect_fuzzy_topic(text: str) -> str | None:
#     """
#     Handles misspellings like 'cvrage', 'benfits'
#     """
#     msg = normalize(text)

#     all_aliases = []
#     alias_to_node = {}

#     for cfg in TOPIC_ROUTING.values():
#         for alias in cfg["aliases"]:
#             all_aliases.append(alias)
#             alias_to_node[alias] = cfg["node"]

#     match = fuzzy_match(msg, all_aliases, cutoff=0.8)
#     if match:
#         return alias_to_node[match]

#     return None
# FLAT_INDEX = {}
# for cfg in TOPIC_ROUTING.values():
#     for alias in cfg["aliases"]:
#         FLAT_INDEX[normalize(alias)] = cfg["node"]

# # Sorted list for faster fuzzy searching
# SEARCHABLE_ALIASES = list(FLAT_INDEX.keys())
# Build clean index for fuzzy matching
def build_clean_index():
    """Build optimized index for fuzzy topic matching"""
    TOPIC_ROUTING = get_topic_routing()
    clean_index = {}
    for cfg in TOPIC_ROUTING.values():
        for alias in cfg["aliases"]:
            clean_alias = normalize(alias)
            clean_index[clean_alias] = cfg["node"]
    return clean_index

def get_clean_index():
    """Get cached clean index or build fresh"""
    global _CLEAN_INDEX_CACHE
    if _CLEAN_INDEX_CACHE is None:
        _CLEAN_INDEX_CACHE = build_clean_index()
    return _CLEAN_INDEX_CACHE

_CLEAN_INDEX_CACHE = None
def detect_fuzzy_topic(message: str) -> str | None:
    """
    Final optimized router for AWS Lambda. 
    Handles 'cliams', full sentences, and multi-word phrases.
    """
    CLEAN_INDEX = get_clean_index()
    SYNCED_ALIAS_LIST = list(CLEAN_INDEX.keys())
    
    clean_text = normalize(message)
    if not clean_text:
        return None

    words = clean_text.split()

    # --- GUARD 1: EXACT MATCH (Zero Latency) ---
    for word in words:
        if word in CLEAN_INDEX:
            return CLEAN_INDEX[word]

    # --- GUARD 2: PHRASE MATCH (Multi-word Logic) ---
    for alias in SYNCED_ALIAS_LIST:
        if " " in alias and alias in clean_text:
            return CLEAN_INDEX[alias]

    # --- GUARD 3: FUZZY FALLBACK (Typos) ---
    for word in words:
        if len(word) < 4:
            continue
            
        matches = get_close_matches(word, SYNCED_ALIAS_LIST, n=1, cutoff=0.8)
        if matches:
            matched_alias = matches[0]
            return CLEAN_INDEX[matched_alias]

    return None
# def detect_fuzzy_topic(text: str) -> str | None:
#     """
#     Optimized for speed and accuracy in full sentences.
#     """
#     clean_text = normalize(text)
#     words = clean_text.split()
    
#     # 1. EXACT MATCH (Fastest - O(1) per word)
#     for word in words:
#         if word in FLAT_INDEX:
#             return FLAT_INDEX[word]
            
#     # 2. PHRASE MATCH (Checks for 'premium payments' etc.)
#     for alias in SEARCHABLE_ALIASES:
#         if " " in alias and alias in clean_text:
#             return FLAT_INDEX[alias]

#     # 3. FUZZY MATCH (Robust Fallback)
#     # Only run on words long enough to be meaningful (ignore 'to', 'my', 'the')
#     for word in words:
#         if len(word) < 4: 
#             continue
            
#         # Limit to 1 match with high 0.8 accuracy
#         matches = get_close_matches(word, SEARCHABLE_ALIASES, n=1, cutoff=0.8)
#         if matches:
#             return FLAT_INDEX[matches[0]]

#     return None