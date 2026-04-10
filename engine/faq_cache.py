# import boto3
# import json
# from collections import defaultdict
# import os

# FAQS = {}
# KEYWORD_INDEX = defaultdict(list)
# FAQ_LOADED = False
# LAST_ETAG = None

# CONFIDENCE_THRESHOLD = 0.45

# S3_BUCKET = os.environ["FAQ_BUCKET"]
# S3_KEY = "faqs.json"

# s3 = boto3.client("s3")


import boto3
import json
from collections import defaultdict
import os
import re
FAQS = {}
KEYWORD_INDEX = defaultdict(list)
FAQ_LOADED = False
LAST_ETAG = None

CONFIDENCE_THRESHOLD = 0.45

S3_BUCKET = os.environ["FAQ_BUCKET"]
S3_KEY = "faqs.json"

s3 = boto3.client("s3")
LINK_INDEX = []
def normalize_internal(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", text.lower())
def load_faq_data(force_reload=False):
    global FAQS, KEYWORD_INDEX, FAQ_LOADED, LAST_ETAG, LINK_INDEX

    head = s3.head_object(Bucket=S3_BUCKET, Key=S3_KEY)
    current_etag = head["ETag"]

    if FAQ_LOADED and not force_reload and current_etag == LAST_ETAG:
        return

    print("📦 Reloading FAQ from S3...")

    response = s3.get_object(Bucket=S3_BUCKET, Key=S3_KEY)
    data = json.loads(response["Body"].read())

    FAQS.clear()
    KEYWORD_INDEX.clear()
    LINK_INDEX.clear()

    for faq in data:
        FAQS[faq["id"]] = faq

        # Build keyword index
        for kw in faq.get("keywords", []):
            KEYWORD_INDEX[kw].append(faq["id"])

        # 🔥 Build LINK INDEX HERE
        for link in faq.get("links", []):
            combined_text = (
                link.get("link_text", "") + " " +
                faq.get("answer", "") + " " +
                " ".join([str(k) for k in faq.get("keywords", []) if k])
            )

            tokens = set(
                normalize_internal(combined_text).split()
            )

            LINK_INDEX.append({
                "link_text": link.get("link_text"),
                "url": link.get("url"),
                "tokens": tokens
            })

    FAQ_LOADED = True
    LAST_ETAG = current_etag

    print("✅ FAQ CACHE READY:", len(FAQS))
    print("🔗 LINK INDEX READY:", len(LINK_INDEX))
