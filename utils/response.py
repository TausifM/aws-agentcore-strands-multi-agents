import json
from decimal import Decimal


def _normalize(item):
    if isinstance(item, list):
        return [_normalize(i) for i in item]
    if isinstance(item, dict):
        return {k: _normalize(v) for k, v in item.items()}
    if isinstance(item, Decimal):
        return int(item) if item % 1 == 0 else float(item)
    return item


def respond(body: dict, status: int = 200) -> dict:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Cache-Control": "no-store",
            # --- CORS HEADERS ---
            "Access-Control-Allow-Origin": "*",  # Allows access from your localhost:5001
            "Access-Control-Allow-Methods": "POST, GET, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type, Authorization"
        },
        "body": json.dumps(_normalize(body))
    }