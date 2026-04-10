import json
import boto3
import math
from decimal import Decimal

REGION = "us-east-1"
TABLE_NAME = "OptumFAQ"
EMBED_MODEL_ID = "amazon.titan-embed-text-v1"

bedrock = boto3.client("bedrock-runtime", region_name=REGION)
dynamodb = boto3.resource("dynamodb", region_name=REGION)
table = dynamodb.Table(TABLE_NAME)


def get_embedding(text: str):
    response = bedrock.invoke_model(
        modelId=EMBED_MODEL_ID,
        body=json.dumps({"inputText": text}),
        contentType="application/json",
        accept="application/json"
    )

    result = json.loads(response["body"].read())
    return result["embedding"]


def cosine_similarity(vec1, vec2):
    dot = sum(a * b for a, b in zip(vec1, vec2))
    norm1 = math.sqrt(sum(a * a for a in vec1))
    norm2 = math.sqrt(sum(b * b for b in vec2))
    return dot / (norm1 * norm2)


def search_faq(user_query: str):
    user_embedding = get_embedding(user_query)

    response = table.scan()
    faqs = response.get("Items", [])

    best_score = -1
    best_match = None

    for faq in faqs:
        stored_embedding = [float(x) for x in faq["embedding"]]
        score = cosine_similarity(user_embedding, stored_embedding)

        if score > best_score:
            best_score = score
            best_match = faq

    print("Best similarity:", best_score)

    if best_score > 0.85:  # threshold
        return best_match["answer"]

    return None
