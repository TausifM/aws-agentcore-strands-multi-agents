"""
AWS Bedrock Guardrails for Content Safety
Validates user input and LLM output against content policies
"""
import boto3
import os

class BedrockGuardrails:
    def __init__(self, guardrail_id=None, guardrail_version="DRAFT"):
        """
        Initialize Bedrock Guardrails client
        
        Args:
            guardrail_id: Your guardrail ID from AWS Console (or set GUARDRAIL_ID env var)
            guardrail_version: Version of guardrail to use (default: DRAFT)
        """
        self.client = boto3.client('bedrock-runtime', region_name=os.getenv('AWS_REGION', 'us-east-1'))
        self.guardrail_id = guardrail_id or os.getenv('GUARDRAIL_ID')
        self.guardrail_version = guardrail_version
        self.enabled = bool(self.guardrail_id)
        
        if not self.enabled:
            print("⚠️ Guardrails disabled - GUARDRAIL_ID not set")
        else:
            print(f"🛡️ Guardrails enabled: {self.guardrail_id} (v{self.guardrail_version})")
    
    def validate_input(self, user_message: str) -> dict:
        """
        Validate user input against guardrails
        
        Returns:
            {
                "allowed": bool,
                "action": "BLOCKED"|"ALLOWED"|"DISABLED",
                "reason": str or None,
                "assessments": list
            }
        """
        if not self.enabled:
            return {
                "allowed": True,
                "action": "DISABLED",
                "reason": None,
                "assessments": []
            }
        
        try:
            response = self.client.apply_guardrail(
                guardrailIdentifier=self.guardrail_id,
                guardrailVersion=self.guardrail_version,
                source="INPUT",
                content=[{
                    "text": {"text": user_message}
                }]
            )
            
            action = response.get("action", "ALLOWED")
            assessments = response.get("assessments", [])
            
            if action == "GUARDRAIL_INTERVENED":
                # Extract blocked reasons
                reasons = []
                for assessment in assessments:
                    # Topic policy violations
                    if "topicPolicy" in assessment:
                        topics = assessment["topicPolicy"].get("topics", [])
                        for topic in topics:
                            if topic.get("action") == "BLOCKED":
                                reasons.append(f"Topic: {topic.get('name', 'Unknown')}")
                    
                    # Content policy violations (hate, violence, sexual, etc.)
                    if "contentPolicy" in assessment:
                        filters = assessment["contentPolicy"].get("filters", [])
                        for filter_item in filters:
                            if filter_item.get("action") == "BLOCKED":
                                reasons.append(f"Content: {filter_item.get('type', 'Unknown')}")
                    
                    # Word policy violations (profanity, custom words)
                    if "wordPolicy" in assessment:
                        words = assessment["wordPolicy"].get("customWords", [])
                        managed_words = assessment["wordPolicy"].get("managedWordLists", [])
                        if words or managed_words:
                            reasons.append("Inappropriate language detected")
                    
                    # PII detection
                    if "sensitiveInformationPolicy" in assessment:
                        pii_entities = assessment["sensitiveInformationPolicy"].get("piiEntities", [])
                        if pii_entities:
                            reasons.append("Personal information detected")
                
                return {
                    "allowed": False,
                    "action": "BLOCKED",
                    "reason": "; ".join(reasons) if reasons else "Policy violation",
                    "assessments": assessments
                }
            
            return {
                "allowed": True,
                "action": "ALLOWED",
                "reason": None,
                "assessments": []
            }
            
        except self.client.exceptions.ValidationException as e:
            print(f"⚠️ Guardrail validation error: {e}")
            # Fail open (allow) for validation errors
            return {
                "allowed": True,
                "action": "ERROR",
                "reason": f"Validation error: {str(e)}",
                "assessments": []
            }
        except Exception as e:
            print(f"❌ Guardrail error: {e}")
            # Fail open (allow) for unexpected errors
            return {
                "allowed": True,
                "action": "ERROR",
                "reason": str(e),
                "assessments": []
            }
    
    def validate_output(self, llm_response: str) -> dict:
        """
        Validate LLM output against guardrails
        
        Returns:
            {
                "allowed": bool,
                "action": "BLOCKED"|"ALLOWED"|"DISABLED",
                "text": str (original or sanitized),
                "reason": str or None
            }
        """
        if not self.enabled:
            return {
                "allowed": True,
                "action": "DISABLED",
                "text": llm_response,
                "reason": None
            }
        
        try:
            response = self.client.apply_guardrail(
                guardrailIdentifier=self.guardrail_id,
                guardrailVersion=self.guardrail_version,
                source="OUTPUT",
                content=[{
                    "text": {"text": llm_response}
                }]
            )
            
            action = response.get("action", "ALLOWED")
            
            if action == "GUARDRAIL_INTERVENED":
                # Get sanitized output if available
                outputs = response.get("outputs", [])
                sanitized_text = outputs[0].get("text", "I apologize, but I cannot provide that information.") if outputs else "I apologize, but I cannot provide that information."
                
                return {
                    "allowed": False,
                    "action": "BLOCKED",
                    "text": sanitized_text,
                    "reason": "Output policy violation - content sanitized"
                }
            
            return {
                "allowed": True,
                "action": "ALLOWED",
                "text": llm_response,
                "reason": None
            }
            
        except Exception as e:
            print(f"⚠️ Output guardrail error: {e}")
            # Fail open - return original text
            return {
                "allowed": True,
                "action": "ERROR",
                "text": llm_response,
                "reason": str(e)
            }
    
    def validate_with_trace(self, user_message: str, llm_response: str) -> dict:
        """
        Validate both input and output with full tracing
        
        Returns:
            {
                "input_allowed": bool,
                "output_allowed": bool,
                "final_text": str,
                "input_check": dict,
                "output_check": dict
            }
        """
        input_check = self.validate_input(user_message)
        
        if not input_check["allowed"]:
            return {
                "input_allowed": False,
                "output_allowed": False,
                "final_text": None,
                "input_check": input_check,
                "output_check": None
            }
        
        output_check = self.validate_output(llm_response)
        
        return {
            "input_allowed": True,
            "output_allowed": output_check["allowed"],
            "final_text": output_check["text"],
            "input_check": input_check,
            "output_check": output_check
        }
