import boto3
import time

_TABLE = boto3.resource("dynamodb").Table("SessionState")


def get_session(user_id: str) -> dict:
    print("🧠 GET SESSION FOR USER:", user_id)

    resp = _TABLE.get_item(
        Key={
            "user_id": user_id
        }
    )

    return resp.get("Item", {})
    
# def save_session(
#     user_id: str,
#     node_id: str,
#     conversation_id: str | None = None,
#     history: list | None = None,
#     last_bot_response: str | None = None,
#     mode: str | None = None,
#     llm_turns: int | None = None,
#     context: dict | None = None  # 🔥 NEW: Store conversation context
# ):
#     """
#     Save session state to DynamoDB with optional context tracking
    
#     Args:
#         context: Optional dict with metadata like last_topic, routing_path, etc.
#     """
#     update_expression = []
#     expression_values = {}
#     expression_names = {}

#     # Always update node + timestamp
#     update_expression.append("#node = :node")
#     expression_values[":node"] = node_id
#     expression_names["#node"] = "currentNode"

#     update_expression.append("#updated = :updated")
#     expression_values[":updated"] = int(time.time())
#     expression_names["#updated"] = "updatedAt"

#     if conversation_id:
#         update_expression.append("#cid = :cid")
#         expression_values[":cid"] = conversation_id
#         expression_names["#cid"] = "conversationId"

#     if history is not None:
#         update_expression.append("#history = :history")
#         expression_values[":history"] = history
#         expression_names["#history"] = "history"

#     if last_bot_response is not None:
#         update_expression.append("#last = :last")
#         expression_values[":last"] = last_bot_response
#         expression_names["#last"] = "last_bot_response"

#     if mode is not None:
#         update_expression.append("#mode = :mode")
#         expression_values[":mode"] = mode
#         expression_names["#mode"] = "mode"

#     if llm_turns is not None:
#         update_expression.append("#turns = :turns")
#         expression_values[":turns"] = llm_turns
#         expression_names["#turns"] = "llm_turns"
    
#     # 🔥 NEW: Store conversation context
#     if context is not None:
#         update_expression.append("#ctx = :ctx")
#         expression_values[":ctx"] = context
#         expression_names["#ctx"] = "context"

#     _TABLE.update_item(
#         Key={"user_id": user_id},
#         UpdateExpression="SET " + ", ".join(update_expression),
#         ExpressionAttributeValues=expression_values,
#         ExpressionAttributeNames=expression_names
#     )

def save_session(
    user_id: str,
    node_id: str,
    conversation_id: str | None = None,
    history: list | None = None,
    last_bot_response: str | None = None,
    mode: str | None = None,
    llm_turns: int | None = None,
    context: dict | None = None,
    *args, **kwargs
):
    """
    Save session state to DynamoDB.

    ✅ history → ONLY a list
    ✅ context → ALL dynamic state (fallback, options, flags)
    """

    update_expression = []
    expression_values = {}
    expression_names = {}

    # ---- Required fields
    update_expression.append("#node = :node")
    expression_values[":node"] = node_id
    expression_names["#node"] = "currentNode"

    update_expression.append("#updated = :updated")
    expression_values[":updated"] = int(time.time())
    expression_names["#updated"] = "updatedAt"

    # ---- Optional fields
    if conversation_id is not None:
        update_expression.append("#cid = :cid")
        expression_values[":cid"] = conversation_id
        expression_names["#cid"] = "conversationId"

    if history is not None:
        update_expression.append("#history = :history")
        expression_values[":history"] = history
        expression_names["#history"] = "history"

    if last_bot_response is not None:
        update_expression.append("#last = :last")
        expression_values[":last"] = last_bot_response
        expression_names["#last"] = "last_bot_response"

    if mode is not None:
        update_expression.append("#mode = :mode")
        expression_values[":mode"] = mode
        expression_names["#mode"] = "mode"

    if llm_turns is not None:
        update_expression.append("#turns = :turns")
        expression_values[":turns"] = llm_turns
        expression_names["#turns"] = "llm_turns"

    # ✅ ALL OTHER SESSION STATE GOES HERE
    if context is not None:
        update_expression.append("#ctx = :ctx")
        expression_values[":ctx"] = context
        expression_names["#ctx"] = "context"

    _TABLE.update_item(
        Key={"user_id": user_id},
        UpdateExpression="SET " + ", ".join(update_expression),
        ExpressionAttributeValues=expression_values,
        ExpressionAttributeNames=expression_names
    )


# def save_session(user_id: str, node_id: str, conversation_id: str | None = None):
#     item = {
#         "user_id": user_id,
#         "currentNode": node_id,
#         "updatedAt": int(time.time())
#     }

#     if conversation_id:
#         item["conversationId"] = conversation_id

#     _TABLE.put_item(Item=item)

    
# def save_session(user_id: str, node_id: str):
#     print("💾 SAVE SESSION:", user_id, "->", node_id)
#     _TABLE.put_item(
#         Item={
#             "user_id": user_id,
#             "currentNode": node_id,
#             "updatedAt": int(time.time())
#         }
#     )