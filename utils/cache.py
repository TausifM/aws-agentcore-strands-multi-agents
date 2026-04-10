"""
🔥 Simple in-memory cache for LLM responses
For production, replace with Redis or DynamoDB
"""
import hashlib
import time
from functools import lru_cache

# In-memory cache with TTL
_CACHE = {}
_CACHE_TTL = 3600  # 1 hour

def get_cache_key(message: str, history: list | None = None) -> str:
    """Generate deterministic cache key from message and recent history"""
    # Normalize message
    normalized = message.lower().strip()
    
    # Include last user message from history for context
    context = ""
    if history and len(history) > 0:
        last_user = next((h["content"] for h in reversed(history) if h["role"] == "user"), "")
        context = last_user[:100]  # First 100 chars
    
    cache_input = f"{normalized}|{context}"
    return hashlib.md5(cache_input.encode()).hexdigest()


def get_cached_response(cache_key: str) -> str | None:
    """Retrieve cached response if not expired"""
    if cache_key in _CACHE:
        cached_data = _CACHE[cache_key]
        if time.time() - cached_data["timestamp"] < _CACHE_TTL:
            print(f"✅ CACHE HIT: {cache_key[:8]}")
            return cached_data["response"]
        else:
            # Expired
            del _CACHE[cache_key]
    return None


def set_cached_response(cache_key: str, response: str, ttl: int = _CACHE_TTL):
    """Store response in cache"""
    _CACHE[cache_key] = {
        "response": response,
        "timestamp": time.time(),
        "ttl": ttl
    }
    
    # Simple cleanup: if cache grows too large, remove oldest entries
    if len(_CACHE) > 1000:
        # Sort by timestamp and keep only newest 800
        sorted_items = sorted(_CACHE.items(), key=lambda x: x[1]["timestamp"], reverse=True)
        _CACHE.clear()
        _CACHE.update(dict(sorted_items[:800]))
    
    print(f"💾 CACHED: {cache_key[:8]} (total: {len(_CACHE)})")
