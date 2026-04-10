import urllib.request
import urllib.error
import base64
import logging
from html.parser import HTMLParser
from typing import Optional, Dict

from engine.agentcore_runtime import runtime_client

# -----------------------------------------------------------------------------
# Configuration
# -----------------------------------------------------------------------------

FAQ_URL = "https://www.optum.com/en/customer-support/patient-support/common-questions.html"

MODEL_ARN = (
    "arn:aws:bedrock:us-east-1::foundation-model/"
    "anthropic.claude-3-haiku-20240307-v1:0"
)

MAX_SOURCE_CHARS = 15000  # prevent token overflow
REQUEST_TIMEOUT = 5

logger = logging.getLogger()
logger.setLevel(logging.INFO)


# -----------------------------------------------------------------------------
# HTML Text Extractor (stdlib only)
# -----------------------------------------------------------------------------

class HTMLTextExtractor(HTMLParser):
    """
    Minimal HTML text extractor.
    Strips script/style/header/footer/nav.
    """

    def __init__(self):
        super().__init__()
        self.result = []
        self.ignore_tags = {"script", "style", "header", "footer", "nav"}
        self._ignore_stack = []

    def handle_starttag(self, tag, attrs):
        if tag in self.ignore_tags:
            self._ignore_stack.append(tag)

    def handle_endtag(self, tag):
        if self._ignore_stack and self._ignore_stack[-1] == tag:
            self._ignore_stack.pop()

    def handle_data(self, data):
        if not self._ignore_stack:
            clean = data.strip()
            if clean:
                self.result.append(clean)

    def get_text(self) -> str:
        return " ".join(self.result)


# -----------------------------------------------------------------------------
# FAQ Answer Retrieval
# -----------------------------------------------------------------------------

def get_faq_answer(user_query: str) -> Optional[Dict]:
    """
    Fetch FAQ page, extract clean text, and ask Bedrock using
    External Sources (BYTE_CONTENT).
    """

    if not user_query or len(user_query.strip()) < 3:
        return None

    try:
        logger.info("Fetching FAQ page...")

        req = urllib.request.Request(
            FAQ_URL,
            headers={
                "User-Agent": "Mozilla/5.0 (LambdaBot/1.0)"
            },
        )

        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        # Parse HTML safely
        parser = HTMLTextExtractor()
        parser.feed(html)
        scraped_text = parser.get_text()

        if not scraped_text:
            logger.warning("FAQ page parsed but empty.")
            return None

        # Limit size to avoid Bedrock token explosion
        if len(scraped_text) > MAX_SOURCE_CHARS:
            scraped_text = scraped_text[:MAX_SOURCE_CHARS]

        logger.info("Calling Bedrock External Sources...")

        encoded = base64.b64encode(scraped_text.encode("utf-8")).decode("utf-8")

        response = runtime_client.retrieve_and_generate(
            input={"text": user_query},
            retrieveAndGenerateConfiguration={
                "type": "EXTERNAL_SOURCES",
                "externalSourcesConfiguration": {
                    "modelArn": MODEL_ARN,
                    "sources": [
                        {
                            "sourceType": "BYTE_CONTENT",
                            "byteContent": {
                                "identifier": "faq-page",
                                "contentType": "text/plain",
                                "data": encoded,
                            },
                        }
                    ],
                },
            },
        )

        # Correct response parsing
        output = response.get("output", {})

        if not isinstance(output, dict):
            logger.warning("Unexpected Bedrock output format.")
            return None

        answer = output.get("text", "").strip()

        if not answer or len(answer) < 10:
            logger.info("No meaningful FAQ answer found.")
            return None

        return {
            "answer": answer,
            "confidence": 0.9,
            "source": "faq_url",
        }

    except urllib.error.URLError as e:
        logger.error(f"FAQ fetch error: {e}")
        return None

    except Exception as e:
        logger.exception(f"Unexpected FAQ error: {e}")
        return None
