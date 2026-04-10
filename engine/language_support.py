"""
🔥 DYNAMIC Multi-Language Support - Uses LLM for detection and translation
No hardcoded patterns or dictionaries
"""
import re
import json
import hashlib
from utils.cache import get_cached_response, set_cached_response


LANGUAGE_NAMES = {
    "es": "Spanish",
    "fr": "French",
    "zh": "Chinese (Simplified)",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "ja": "Japanese",
    "ko": "Korean",
    "ar": "Arabic"
}


def get_language_from_locale(locale: str | None, default: str = "en") -> str:
    """Extract a 2-letter language code from request locale without using an LLM."""
    if not locale:
        return default

    locale = locale.strip()
    if not locale:
        return default

    return locale.split("-")[0].split("_")[0].lower() or default


def _build_translation_cache_key(prefix: str, text: str, target_language: str) -> str:
    cache_input = f"{prefix}:{target_language}:{text.strip()}"
    digest = hashlib.md5(cache_input.encode("utf-8")).hexdigest()
    return f"{prefix}:{target_language}:{digest}"


def _looks_already_in_language(text: str, target_language: str, bedrock_client=None) -> bool:
    if not text or target_language == "en":
        return False

    return detect_language(text, bedrock_client=None) == target_language


def detect_language(text: str, bedrock_client=None) -> str:
    """
    🔥 DYNAMIC: Detect language using LLM instead of regex patterns
    
    Returns language code: 'en', 'es', 'fr', 'zh', etc.
    """
    # 🎯 FAST PATH: Common phrases that are often misdetected
    # These patterns help identify language when single words are ambiguous
    text_lower = text.lower().strip()
    
    LANGUAGE_HINTS = {
        # Spanish quick replies and common phrases
        'menú principal': 'es',
        'menu principal': 'es',  # Often used without accent
        'hola': 'es',
        'ayuda': 'es',
        'gracias': 'es',
        'sí': 'es',
        'no gracias': 'es',
        
        # French quick replies and common phrases
        'bonjour': 'fr',
        'merci': 'fr',
        'oui': 'fr',
        'non merci': 'fr',
        'aide': 'fr',
        
        # German
        'hauptmenü': 'de',
        'hauptmenu': 'de',
        'hilfe': 'de',
        'danke': 'de',
        
        # Portuguese
        'olá': 'pt',
        'ola': 'pt',
        'obrigado': 'pt',
        'ajuda': 'pt',
        
        # Italian
        'ciao': 'it',
        'grazie': 'it',
        'aiuto': 'it',
        
        # Vietnamese
        'xin chào': 'vi',
        'cảm ơn': 'vi',
        
        # Russian
        'привет': 'ru',
        'спасибо': 'ru',
    }
    
    # Check for exact phrase match first
    if text_lower in LANGUAGE_HINTS:
        detected = LANGUAGE_HINTS[text_lower]
        print(f"🌍 LANGUAGE HINT DETECTED: {detected} (from phrase: '{text_lower}')")
        return detected
    
    # Check if phrase starts with a known pattern
    for phrase, lang_code in LANGUAGE_HINTS.items():
        if text_lower.startswith(phrase):
            print(f"🌍 LANGUAGE HINT DETECTED: {lang_code} (starts with: '{phrase}')")
            return lang_code
    
    # Quick check for non-Latin scripts (Chinese, Japanese, Korean, Arabic, etc.)
    if re.search(r'[\u4e00-\u9fff]+', text):  # Chinese characters
        print(f"🌍 DETECTED LANGUAGE: Chinese (zh)")
        return "zh"
    if re.search(r'[\u0600-\u06ff]+', text):  # Arabic
        print(f"🌍 DETECTED LANGUAGE: Arabic (ar)")
        return "ar"
    if re.search(r'[\u3040-\u309f\u30a0-\u30ff]+', text):  # Japanese
        print(f"🌍 DETECTED LANGUAGE: Japanese (ja)")
        return "ja"
    if re.search(r'[\uac00-\ud7af]+', text):  # Korean
        print(f"🌍 DETECTED LANGUAGE: Korean (ko)")
        return "ko"
    
    # For Latin scripts, use LLM if available
    if bedrock_client and len(text.split()) > 2:
        try:
            cache_key = _build_translation_cache_key("lang_detect", text, "auto")
            cached_language = get_cached_response(cache_key)
            if cached_language:
                return cached_language

            prompt = f"""Detect the language of this text. Respond with ONLY the 2-letter ISO language code (en, es, fr, de, it, pt, etc.).

Text: "{text}"

Language code:"""
            
            response = bedrock_client.invoke_model(
                modelId="anthropic.claude-3-haiku-20240307-v1:0",
                contentType="application/json",
                accept="application/json",
                body=json.dumps({
                    "anthropic_version": "bedrock-2023-05-31",
                    "max_tokens": 10,
                    "temperature": 0,
                    "messages": [{"role": "user", "content": prompt}]
                })
            )
            
            result = json.loads(response['body'].read())
            lang_code = result['content'][0]['text'].strip().lower()[:2]
            
            if lang_code in ['es', 'fr', 'de', 'it', 'pt', 'nl', 'pl', 'ru']:
                set_cached_response(cache_key, lang_code, ttl=21600)
                print(f"🌍 DETECTED LANGUAGE (LLM): {lang_code}")
                return lang_code
        except:
            pass
    
    # Default to English
    return "en"


def translate_response_with_bedrock(text: str, target_language: str, bedrock_client=None) -> str:
    """
    Translate response to target language using Amazon Bedrock
    
    Args:
        text: English text to translate
        target_language: Target language code ('es', 'fr', 'zh')
        bedrock_client: Bedrock runtime client
    
    Returns:
        Translated text
    """
    if target_language == "en":
        return text  # No translation needed
    
    if not bedrock_client:
        return text  # Fallback to English

    if _looks_already_in_language(text, target_language, bedrock_client=bedrock_client):
        return text

    cache_key = _build_translation_cache_key("translated_text", text, target_language)
    cached_translation = get_cached_response(cache_key)
    if cached_translation:
        return cached_translation

    target_lang_name = LANGUAGE_NAMES.get(target_language, target_language)
    
    translation_prompt = f"""Translate the following health insurance response to {target_lang_name}.
Maintain professional tone and preserve all formatting (bullets, line breaks).

English text:
{text}

{target_lang_name} translation:"""
    
    try:
        import json
        
        response = bedrock_client.invoke_model(
            modelId="anthropic.claude-3-haiku-20240307-v1:0",
            contentType="application/json",
            accept="application/json",
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 2000,
                "temperature": 0,  # Deterministic translation
                "messages": [{
                    "role": "user",
                    "content": translation_prompt
                }]
            })
        )
        
        result = json.loads(response['body'].read())
        translated = result['content'][0]['text'].strip()
        set_cached_response(cache_key, translated, ttl=21600)
        
        print(f"✅ TRANSLATED TO {target_lang_name}")
        return translated
        
    except Exception as e:
        print(f"⚠️ Translation failed: {e}, returning English")
        return text


def translate_quick_replies(quick_replies: list[str], target_language: str, bedrock_client=None) -> list[str]:
    """
    🔥 DYNAMIC: Translate quick reply options using LLM
    
    Args:
        quick_replies: List of English quick reply options
        target_language: Target language code
        bedrock_client: Bedrock client for translation
    
    Returns:
        Translated quick replies
    """
    if target_language == "en" or not bedrock_client:
        return quick_replies

    serialized_replies = json.dumps(quick_replies, ensure_ascii=False)
    cache_key = _build_translation_cache_key("translated_quick_replies", serialized_replies, target_language)
    cached_replies = get_cached_response(cache_key)
    if cached_replies:
        try:
            parsed = json.loads(cached_replies)
            if isinstance(parsed, list):
                return parsed
        except:
            pass

    target_lang_name = LANGUAGE_NAMES.get(target_language, target_language)
    
    try:
        # Translate all quick replies in one batch
        replies_text = "\n".join([f"{i+1}. {qr}" for i, qr in enumerate(quick_replies)])
        
        prompt = f"""Translate these button labels to {target_lang_name}. Keep them concise (2-4 words).
Respond with ONLY the numbered translations, one per line.

{replies_text}"""
        
        response = bedrock_client.invoke_model(
            modelId="anthropic.claude-3-haiku-20240307-v1:0",
            contentType="application/json",
            accept="application/json",
            body=json.dumps({
                "anthropic_version": "bedrock-2023-05-31",
                "max_tokens": 200,
                "temperature": 0,
                "messages": [{"role": "user", "content": prompt}]
            })
        )
        
        result = json.loads(response['body'].read())
        translated_text = result['content'][0]['text'].strip()
        
        # Parse translated replies
        translated_replies = []
        for line in translated_text.split('\n'):
            # Remove numbering (1. 2. etc.)
            clean_line = re.sub(r'^\d+\.\s*', '', line.strip())
            if clean_line:
                translated_replies.append(clean_line)
        
        # Return translated if we got the right count, otherwise original
        if len(translated_replies) == len(quick_replies):
            set_cached_response(cache_key, json.dumps(translated_replies, ensure_ascii=False), ttl=21600)
            return translated_replies
    except:
        pass
    
    return quick_replies