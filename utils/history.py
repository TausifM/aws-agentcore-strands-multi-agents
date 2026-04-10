from boto3.dynamodb.conditions import Key

def get_history(table, user_id):
    response = table.query(
        KeyConditionExpression=Key("userId").eq(user_id)
    )
    return response.get("Items", [])


def save_message(table, user_id, role, content):
    table.put_item(
        Item={
            "userId": user_id,          # ✅ MATCH TABLE KEY
            "timestamp": int(__import__("time").time()),
            "role": role,
            "content": content
        }
    )