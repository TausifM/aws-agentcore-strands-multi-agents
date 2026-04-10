def extract_aliases(qr: dict) -> list[str]:
    """
    Safely extract aliases from a quickReply item
    regardless of DynamoDB shape.
    """
    aliases = qr.get("aliases", [])

    if isinstance(aliases, list):
        return aliases

    return []
