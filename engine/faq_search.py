import re
import json
import math
import os
from collections import defaultdict
from difflib import SequenceMatcher
from engine.agentcore_runtime import invoke_agent_runtime
from engine.faq_cache import FAQS, KEYWORD_INDEX, CONFIDENCE_THRESHOLD
from utils.normalize import normalize

_AGENT_RUNTIME_ARN = os.environ["AGENT_RUNTIME_ARN"]

def tokenize(text: str):
    return normalize(text).split()


def fuzzy_match_token(token: str):
    best_match = None
    best_score = 0

    for keyword in KEYWORD_INDEX.keys():
        score = SequenceMatcher(None, token, keyword).ratio()
        if score > 0.85 and score > best_score:
            best_score = score
            best_match = keyword

    return best_match

def normalizeInternal(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", text.lower())

def build_link_index(faqs):

    link_index = []

    for faq in faqs:
        answer = faq.get("answer", "")
        keywords = faq.get("keywords", [])

        for link in faq.get("links", []):

            combined_text = (
                link.get("link_text", "") + " " +
                answer + " " +
                " ".join([str(k) for k in keywords if k])
            )

            raw_tokens = normalizeInternal(combined_text).split()

            normalized_tokens = {
                normalize_token(t)
                for t in raw_tokens
                if t not in STOPWORDS
            }

            link_index.append({
                "link_text": link.get("link_text"),
                "url": link.get("url"),
                "tokens": normalized_tokens
            })

    return link_index
STOPWORDS = {
    "the", "is", "are", "a", "an", "to", "for",
    "of", "and", "or", "in", "on", "with",
    "how", "what", "can", "do", "i", "my",
    "your", "from", "we", "you", "this", "that"
}

def normalize_token(token: str):
    token = token.lower()

    # Remove plural 's'
    if token.endswith("s"):
        token = token[:-1]

    return token
def match_relevant_links(message: str, link_index: list, min_matches: int = 2):

    if not isinstance(link_index, list):
        print("LINK_INDEX NOT LIST")
        return []

    raw_tokens = normalizeInternal(message).split()
    msg_tokens = {
        normalize_token(t)
        for t in raw_tokens
        if t not in STOPWORDS
    }

    print("MSG TOKENS:", msg_tokens)
    print("TOTAL LINKS IN INDEX:", len(link_index))

    matched_links = []

    for link in link_index:

        link_tokens = link.get("tokens", set())
        print("LINK TOKENS:", link_tokens)

        if not link_tokens:
            print("EMPTY TOKENS — SKIPPING")
            continue

        intersection = msg_tokens.intersection(link_tokens)
        print("INTERSECTION:", intersection)

        if len(intersection) >= min_matches:
            print("MATCH FOUND")
            matched_links.append({
                "link_text": link.get("link_text"),
                "url": link.get("url")
            })

    print("FINAL MATCHED LINKS:", matched_links)

    return matched_links[:3]

# --------------------------------------------------
# ✅ TEXT NORMALIZATION
# --------------------------------------------------

def normalize(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", text.lower())


def _tokenize(text: str) -> set[str]:
    return {
        t for t in normalize(text).split()
        if len(t) > 2 and t.isalpha()
    }


# --------------------------------------------------
# ✅ FUNCTION WORDS (NOT GREETINGS)
# --------------------------------------------------
# These carry NO semantic intent on their own
SEMANTIC_STOP_TOKENS = {
    "how", "are", "is", "am", "was", "were",
    "you", "your", "i", "me", "my", "we", "us",
    "do", "does", "did",
    "can", "could", "should", "would",
    "what", "when", "where", "why",
}


# --------------------------------------------------
# ✅ NLP HELPERS
# --------------------------------------------------

def extract_ngrams(text: str, n: int = 2) -> set[str]:
    words = normalize(text).split()
    return {
        " ".join(words[i:i+n])
        for i in range(len(words) - n + 1)
    }


def compute_tfidf_score(
    query_tokens: set[str],
    doc_tokens: set[str],
    total_docs: int,
    doc_freq: dict
) -> float:
    score = 0.0
    for token in query_tokens:
        if token in doc_tokens:
            df = doc_freq.get(token, 1)
            idf = math.log((total_docs + 1) / (df + 1)) + 1
            score += idf
    return score


def semantic_overlap_ratio(
    message_tokens: set[str],
    faq_tokens: set[str]
) -> float:
    if not message_tokens or not faq_tokens:
        return 0.0
    overlap = message_tokens & faq_tokens
    return len(overlap) / len(message_tokens)


def expand_tokens_with_fuzzy(
    tokens: set[str],
    all_keywords: set[str],
    threshold: float = 0.88
) -> set[str]:
    expanded = set(tokens)
    for token in tokens:
        for keyword in all_keywords:
            if keyword in expanded:
                continue
            if SequenceMatcher(None, token, keyword).ratio() >= threshold:
                expanded.add(keyword)
    return expanded


# --------------------------------------------------
# ✅ FINAL FAQ MATCHER (ROBUST)
# --------------------------------------------------

def find_all_matching_faqs(
    message: str,
    faqs: list,
    min_score_threshold: float = 2.0,
    max_results: int = 3,
    min_overlap_ratio: float = 0.25
):
    if not isinstance(faqs, list) or not faqs:
        return []

    # ---- Normalize message
    msg_tokens = _tokenize(message)

    # ✅ Remove non‑semantic (function) words
    semantic_msg_tokens = msg_tokens - SEMANTIC_STOP_TOKENS

    # ✅ If nothing meaningful remains → conversational input
    if not semantic_msg_tokens:
        return []

    msg_bigrams = extract_ngrams(message, 2)

    # ---- Build FAQ token space
    doc_freq = defaultdict(int)
    all_keywords = set()
    faq_token_cache = []

    for faq in faqs:
        if not isinstance(faq, dict):
            continue

        faq_tokens = set()
        faq_tokens |= _tokenize(faq.get("question", ""))

        for kw in faq.get("keywords", []):
            kw_tokens = _tokenize(kw)
            faq_tokens |= kw_tokens
            all_keywords |= kw_tokens

        faq_token_cache.append((faq, faq_tokens))

        for token in faq_tokens:
            doc_freq[token] += 1

    total_docs = len(faq_token_cache)

    # ✅ Expand message tokens using fuzzy similarity
    semantic_msg_tokens = expand_tokens_with_fuzzy(
        semantic_msg_tokens,
        all_keywords
    )

    scored_faqs = []

    # ---- Score FAQs
    for faq, faq_tokens in faq_token_cache:
        overlap_ratio = semantic_overlap_ratio(
            semantic_msg_tokens,
            faq_tokens
        )

        # ✅ Semantic eligibility gate
        if overlap_ratio < min_overlap_ratio:
            continue

        score = 0.0

        # Keywords TF‑IDF
        keyword_tokens = set()
        for kw in faq.get("keywords", []):
            keyword_tokens |= _tokenize(kw)

        if keyword_tokens:
            score += compute_tfidf_score(
                semantic_msg_tokens,
                keyword_tokens,
                total_docs,
                doc_freq
            ) * 5

        # Question TF‑IDF
        question_tokens = _tokenize(faq.get("question", ""))
        if question_tokens:
            score += compute_tfidf_score(
                semantic_msg_tokens,
                question_tokens,
                total_docs,
                doc_freq
            ) * 3

        # N‑gram bonus
        faq_text = f"{faq.get('question','')} {' '.join(faq.get('keywords', []))}".lower()
        for bigram in msg_bigrams:
            if bigram in faq_text:
                score += 2

        if score >= min_score_threshold:
            faq_with_score = faq.copy()
            faq_with_score["_match_score"] = round(score, 2)
            faq_with_score["_overlap_ratio"] = round(overlap_ratio, 2)
            scored_faqs.append(faq_with_score)

    scored_faqs.sort(key=lambda x: x["_match_score"], reverse=True)

    return scored_faqs[:max_results]
def get_faq_topics():
    """
    Returns FAQ topics for LLM routing (titles only).
    """
    return [faq.get("question") for faq in FAQS.values()]
def deterministic_match_faq(message: str, faqs: list, use_fuzzy: bool = True, use_embeddings: bool = False):
    """
    🔥 FULLY DYNAMIC FAQ MATCHING - Works for ANY domain
    
    Features:
    - TF-IDF scoring (automatic term importance weighting)
    - Fuzzy matching for typos (automatic synonym detection)
    - N-gram matching for multi-word phrases (no hardcoding needed)
    - Optional vector embeddings for semantic search
    - Zero hardcoded keywords/phrases/synonyms
    
    Args:
        message: User query
        faqs: List of FAQ dictionaries
        use_fuzzy: Enable fuzzy matching for typos (default: True)
        use_embeddings: Use vector embeddings if available (default: False)
    
    Returns:
        Best matching FAQ dict or None
    """
    if not isinstance(faqs, list) or not faqs:
        return None

    # Normalize message
    msg_normalized = normalize(message)
    msg_tokens = set(msg_normalized.split())
    msg_bigrams = extract_ngrams(message, 2)  # 2-word phrases
    msg_trigrams = extract_ngrams(message, 3)  # 3-word phrases
    
    # Build document frequency map (for TF-IDF)
    doc_freq = defaultdict(int)
    all_keywords = set()
    
    for faq in faqs:
        if not isinstance(faq, dict):
            continue
            
        # Collect all tokens from this FAQ
        faq_tokens = set()
        faq_tokens.update(normalize(faq.get("question", "")).split())
        faq_tokens.update(normalize(faq.get("answer", "")[:500]).split())
        
        for kw in faq.get("keywords", []):
            kw_normalized = normalize(kw)
            faq_tokens.update(kw_normalized.split())
            all_keywords.add(kw_normalized)
        
        # Count document frequency
        for token in faq_tokens:
            doc_freq[token] += 1
    
    total_docs = len(faqs)
    
    # Optionally expand with fuzzy matching
    if use_fuzzy and all_keywords:
        msg_tokens = expand_tokens_with_fuzzy(msg_tokens, all_keywords)
    
    # Score each FAQ
    best_score = 0
    best_faq = None
    
    for faq in faqs:
        if not isinstance(faq, dict):
            continue

        score = 0
        
        # 1. Exact question match (highest priority)
        faq_question_normalized = normalize(faq.get("question", ""))
        if msg_normalized == faq_question_normalized:
            print(f"✅ EXACT MATCH: {faq.get('question', '')[:60]}")
            return faq
        
        # 2. Keywords TF-IDF scoring (high weight)
        keyword_tokens = set()
        for kw in faq.get("keywords", []):
            keyword_tokens.update(normalize(kw).split())
        
        if keyword_tokens:
            kw_score = compute_tfidf_score(msg_tokens, keyword_tokens, total_docs, doc_freq)
            score += kw_score * 5  # High weight for keywords
        
        # 3. Question TF-IDF scoring (medium weight)
        question_tokens = set(normalize(faq.get("question", "")).split())
        if question_tokens:
            q_score = compute_tfidf_score(msg_tokens, question_tokens, total_docs, doc_freq)
            score += q_score * 3  # Medium weight
        
        # 4. Answer TF-IDF scoring (low weight)
        answer_tokens = set(normalize(faq.get("answer", "")[:500]).split())
        if answer_tokens:
            a_score = compute_tfidf_score(msg_tokens, answer_tokens, total_docs, doc_freq)
            score += a_score * 1  # Low weight
        
        # 5. N-gram (phrase) matching bonus
        faq_text = f"{faq.get('question', '')} {' '.join([str(k) for k in faq.get('keywords', [])])}".lower()
        phrase_matches = 0
        
        for bigram in msg_bigrams:
            if bigram in faq_text:
                phrase_matches += 1
        
        for trigram in msg_trigrams:
            if trigram in faq_text:
                phrase_matches += 2  # Trigrams are more specific
        
        score += phrase_matches * 2
        
        # Track best match
        if score > best_score:
            best_score = score
            best_faq = faq
    
    # Dynamic threshold based on query length
    min_tokens = max(len(msg_tokens), 3)
    threshold = min_tokens * 0.8  # Require 80% of tokens to have some match
    
    if best_faq and best_score >= threshold:
        question_preview = best_faq.get('question', '')[:60] if best_faq else 'N/A'
        print(f"✅ FAQ MATCH: score={best_score:.2f}, threshold={threshold:.2f}, question={question_preview}")
        return best_faq

    print(f"❌ No FAQ match (best score: {best_score:.2f}, threshold: {threshold:.2f})")
    
    return None


def combine_faq_answers(faqs: list, max_length: int = 800) -> dict | None:
    """
    Combine multiple FAQ answers into one comprehensive response
    
    Args:
        faqs: List of FAQ dictionaries
        max_length: Maximum combined answer length
    
    Returns:
        dict with combined message and links
    """
    if not faqs:
        return None
    
    if len(faqs) == 1:
        return faqs[0]
    
    # Build combined response
    sections = []
    all_links = []
    
    for i, faq in enumerate(faqs):
        question = faq.get("question", "")
        answer = faq.get("answer", "")
        
        # Truncate long answers
        if len(answer) > 300:
            answer = answer[:300].rsplit('.', 1)[0] + "..."
        
        # Add section with numbered topic
        if len(faqs) > 1:
            sections.append(f"**{i+1}. {question}**\n\n{answer}")
        else:
            sections.append(answer)
        
        # Collect all unique links
        for link in faq.get("links", []):
            if link not in all_links:
                all_links.append(link)
    
    combined_message = "\n\n---\n\n".join(sections)
    
    # Truncate if too long
    if len(combined_message) > max_length:
        combined_message = combined_message[:max_length].rsplit('.', 1)[0] + "..."
        combined_message += "\n\n*For more details, see the links below.*"
    
    return {
        "answer": combined_message,
        "links": all_links[:5],  # Max 5 links
        "multi_topic": True,
        "topic_count": len(faqs)
    }

# def search_faq(message: str):
#     tokens = tokenize(message)
#     scores = defaultdict(int)

#     for token in tokens:

#         if token in KEYWORD_INDEX:
#             for faq_id in KEYWORD_INDEX[token]:
#                 scores[faq_id] += 3
#         else:
#             similar = fuzzy_match_token(token)
#             if similar:
#                 for faq_id in KEYWORD_INDEX[similar]:
#                     scores[faq_id] += 2

#     if not scores:
#         return None, 0.0

#     best_faq = max(scores, key=scores.get)
#     best_score = scores[best_faq]

#     confidence = min(best_score / 10, 1.0)

#     if confidence < CONFIDENCE_THRESHOLD:
#         return None, confidence

#     return FAQS[best_faq]["answer"], confidence
def search_faq(message: str):
    tokens = tokenize(message)
    scores = defaultdict(int)

    # 🔥 1️⃣ Exact Question Match First (Fast Path)
    normalized_message = normalize(message)

    for faq_id, faq in FAQS.items():
        if normalize(faq["question"]) == normalized_message:
            return faq, 1.0

    # 🔥 2️⃣ Keyword Scoring
    for token in tokens:

        if token in KEYWORD_INDEX:
            for faq_id in KEYWORD_INDEX[token]:
                scores[faq_id] += 3
        else:
            similar = fuzzy_match_token(token)
            if similar:
                for faq_id in KEYWORD_INDEX[similar]:
                    scores[faq_id] += 2

    if not scores:
        return None, 0.0

    best_faq_id = max(scores.keys(), key=lambda k: scores[k])
    best_score = scores[best_faq_id]

    # Normalize by query length (more intelligent confidence)
    confidence = min(best_score / (len(tokens) * 3), 1.0)

    if confidence < CONFIDENCE_THRESHOLD:
        return None, confidence

    return FAQS[best_faq_id], confidence
def llm_match_faq(message: str, session_id: str):
    """
    Uses LLM to determine if the user message matches any FAQ.
    Returns FAQ ID if match found, else None.
    """

    # Build compact FAQ list
    faq_summaries = []

    for faq_id, faq in FAQS.items():
        faq_summaries.append({
            "id": faq_id,
            "question": faq["question"],
            "keywords": faq.get("keywords", [])
        })

    prompt = f"""
You are an FAQ matcher.

User message:
"{message}"

Here are available FAQs:
{faq_summaries}

Return ONLY JSON:
{{"faq_id": "<id>"}} 
If no FAQ matches, return:
{{"faq_id": null}}

Do not explain.
"""

    raw = invoke_agent_runtime(
        agent_runtime_arn=_AGENT_RUNTIME_ARN,
        prompt="You are a strict JSON classifier.",
        user_message=prompt,
        session_id=session_id
    )

    try:
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        if not match:
            return None

        parsed = json.loads(match.group())
        return parsed.get("faq_id")
    except:
        return None

# def classify_with_fast_model(message: str, session_id: str):
#     """
#     Uses a smaller/cheaper model for intent classification.
#     """

#     prompt = f"""
# Classify the user message into one of:
# [faq, billing, claims, prescription, coverage, account, other]

# Message:
# "{message}"

# Return JSON:
# {{"intent": "..."}}
# """

#     raw = invoke_agent_runtime(
#         agent_runtime_arn=_FAST_MODEL_ARN,  # 👈 small model
#         prompt="You are a strict classifier.",
#         user_message=prompt,
#         session_id=session_id
#     )

#     try:
#         import json, re
#         match = re.search(r"\{.*\}", raw, re.DOTALL)
#         parsed = json.loads(match.group())
#         return parsed.get("intent", "other")
#     except:
#         return "other"