from utils.request import parse_chat_request, BadRequestError
from utils.response import respond
from engine.router import handle_request
from db.conversation_nodes import get_node
from engine.response import build_response

def cors_headers():
    return {
        "Access-Control-Allow-Origin": "https://optum-insight-aarp-agentcore.vercel.app",
        "Access-Control-Allow-Methods": "POST, OPTIONS",
        "Access-Control-Allow-Headers": "Content-Type, Authorization",
        "Access-Control-Allow-Credentials": "true"
    }
    
def lambda_handler(event, context):
    # ✅ 0. Handle CORS preflight (OPTIONS)
    method = event.get("requestContext", {}).get("http", {}).get("method")
    if method == "OPTIONS":
        return {
            "statusCode": 200,
            "headers": cors_headers(),
            "body": ""
        }

    # ✅ 1. Handle ALB health check
    if event.get('headers', {}).get('user-agent') == 'ELB-HealthChecker/2.0':
        return {
            "statusCode": 200,
            "isBase64Encoded": False,
            "headers": {
                "Content-Type": "application/json",
                **cors_headers()
            },
            "body": "{\"status\": \"healthy\"}"
        }

    try:
        req = parse_chat_request(event)
        print("🔹 PARSED REQUEST:", req)

        result = handle_request(req)
        print("✅ RESULT:", result)

        response = respond(result)
        response["headers"] = {
            **response.get("headers", {}),
            **cors_headers()
        }
        return response

    except BadRequestError as e:
        print("❌ BAD REQUEST ERROR:", str(e))
        node = get_node("ESCALATION")
        response = respond(build_response(node, source="dynamodb"))
        response["headers"] = {
            **response.get("headers", {}),
            **cors_headers()
        }
        return response

    except Exception as e:
        print("🔥 UNHANDLED ERROR:", repr(e))
        node = get_node("ESCALATION")
        response = respond(build_response(node, source="dynamodb"))
        response["headers"] = {
            **response.get("headers", {}),
            **cors_headers()
        }
        return response