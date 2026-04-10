"""
CloudWatch GenAI Observability
Track LLM performance, costs, errors, and token usage
"""
import boto3
import time
import json
import os
from datetime import datetime
from typing import Optional
from botocore.exceptions import ClientError

class GenAIObservability:
    def __init__(self, namespace="GenAI/AgentCore", log_group="/aws/genai/agentcore"):
        """
        Initialize CloudWatch observability
        
        Args:
            namespace: CloudWatch metrics namespace
            log_group: CloudWatch Logs group name
        """
        self.cloudwatch = boto3.client('cloudwatch', region_name=os.getenv('AWS_REGION', 'us-east-1'))
        self.logs = boto3.client('logs', region_name=os.getenv('AWS_REGION', 'us-east-1'))
        self.namespace = namespace
        self.log_group = log_group
        self.log_stream = f"session-{datetime.now().strftime('%Y-%m-%d-%H')}"
        self.enabled = os.getenv('ENABLE_OBSERVABILITY', 'true').lower() == 'true'
        
        if not self.enabled:
            print("⚠️ GenAI Observability disabled")
            return
        
        # Ensure log group and stream exist
        self._ensure_log_group()
        print(f"📊 GenAI Observability enabled: {namespace} | {log_group}")
    
    def _ensure_log_group(self):
        """Create log group and stream if not exists"""
        try:
            # Create log group
            try:
                self.logs.create_log_group(logGroupName=self.log_group)
                print(f"✅ Created log group: {self.log_group}")
            except self.logs.exceptions.ResourceAlreadyExistsException:
                pass
            
            # Set retention policy (30 days)
            try:
                self.logs.put_retention_policy(
                    logGroupName=self.log_group,
                    retentionInDays=30
                )
            except Exception as e:
                print(f"⚠️ Could not set retention policy: {e}")
            
            # Create log stream
            try:
                self.logs.create_log_stream(
                    logGroupName=self.log_group,
                    logStreamName=self.log_stream
                )
                print(f"✅ Created log stream: {self.log_stream}")
            except self.logs.exceptions.ResourceAlreadyExistsException:
                pass
                
        except Exception as e:
            print(f"⚠️ Log group setup warning: {e}")
            self.enabled = False
    
    def track_llm_invocation(self, 
                            user_id: str,
                            message: str,
                            response: str,
                            model_id: str,
                            latency_ms: float,
                            input_tokens: Optional[int] = None,
                            output_tokens: Optional[int] = None,
                            intent: str = "unknown",
                            routing_strategy: str = "llm",
                            success: bool = True,
                            error: Optional[str] = None,
                            guardrail_input_blocked: bool = False,
                            guardrail_output_blocked: bool = False,
                            cache_hit: bool = False,
                            faq_assisted: bool = False):
        """
        Track comprehensive LLM invocation metrics
        
        Args:
            user_id: User identifier
            message: User's message (truncated for privacy)
            response: LLM response (truncated for privacy)
            model_id: Bedrock model ID
            latency_ms: Total latency in milliseconds
            input_tokens: Input token count
            output_tokens: Output token count
            intent: Detected intent
            routing_strategy: llm|hybrid|flow|agent
            success: Whether invocation succeeded
            error: Error message if failed
            guardrail_input_blocked: Input blocked by guardrails
            guardrail_output_blocked: Output blocked by guardrails
            cache_hit: Whether response was from cache
            faq_assisted: Whether FAQ context was used
        """
        if not self.enabled:
            return
        
        timestamp = int(time.time() * 1000)
        
        # Estimate tokens if not provided
        if input_tokens is None:
            input_tokens = int(len(message.split()) * 1.3)  # Rough estimate
        if output_tokens is None:
            output_tokens = int(len(response.split()) * 1.3)
        
        total_tokens = input_tokens + output_tokens
        
        # Calculate estimated cost (Claude 3 Haiku pricing as of 2024)
        # Input: $0.25 per 1M tokens, Output: $1.25 per 1M tokens
        input_cost = (input_tokens / 1_000_000) * 0.25
        output_cost = (output_tokens / 1_000_000) * 1.25
        total_cost = input_cost + output_cost
        
        # Skip cost if cache hit (no LLM call)
        if cache_hit:
            total_cost = 0
        
        # CloudWatch Metrics
        metrics = [
            {
                'MetricName': 'LLMLatency',
                'Value': latency_ms,
                'Unit': 'Milliseconds',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'ModelId', 'Value': model_id},
                    {'Name': 'Intent', 'Value': intent},
                    {'Name': 'RoutingStrategy', 'Value': routing_strategy}
                ]
            },
            {
                'MetricName': 'TotalTokens',
                'Value': total_tokens,
                'Unit': 'Count',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'ModelId', 'Value': model_id}
                ]
            },
            {
                'MetricName': 'LLMCost',
                'Value': total_cost,
                'Unit': 'None',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'ModelId', 'Value': model_id}
                ]
            },
            {
                'MetricName': 'LLMInvocations',
                'Value': 1,
                'Unit': 'Count',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'ModelId', 'Value': model_id},
                    {'Name': 'Intent', 'Value': intent},
                    {'Name': 'Success', 'Value': str(success)}
                ]
            }
        ]
        
        # Add cache hit metric
        if cache_hit:
            metrics.append({
                'MetricName': 'CacheHit',
                'Value': 1,
                'Unit': 'Count',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'CacheType', 'Value': 'LLMResponse'}
                ]
            })
        
        # Add guardrail metrics
        if guardrail_input_blocked:
            metrics.append({
                'MetricName': 'GuardrailBlocked',
                'Value': 1,
                'Unit': 'Count',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'Source', 'Value': 'Input'}
                ]
            })
        
        if guardrail_output_blocked:
            metrics.append({
                'MetricName': 'GuardrailBlocked',
                'Value': 1,
                'Unit': 'Count',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'Source', 'Value': 'Output'}
                ]
            })
        
        # Add error metric
        if not success:
            metrics.append({
                'MetricName': 'LLMErrors',
                'Value': 1,
                'Unit': 'Count',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'ModelId', 'Value': model_id},
                    {'Name': 'ErrorType', 'Value': error or 'Unknown'}
                ]
            })
        
        # Add FAQ assisted metric
        if faq_assisted:
            metrics.append({
                'MetricName': 'FAQAssisted',
                'Value': 1,
                'Unit': 'Count',
                'Timestamp': datetime.now(),
                'Dimensions': [
                    {'Name': 'Intent', 'Value': intent}
                ]
            })
        
        # Push metrics to CloudWatch (batched)
        try:
            # CloudWatch allows max 1000 metrics per request, split if needed
            batch_size = 20
            for i in range(0, len(metrics), batch_size):
                batch = metrics[i:i + batch_size]
                self.cloudwatch.put_metric_data(
                    Namespace=self.namespace,
                    MetricData=batch
                )
        except Exception as e:
            print(f"⚠️ Failed to push metrics to CloudWatch: {e}")
        
        # Structured logs for analysis
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "user_id": user_id,
            "message": message[:200],  # Truncate for privacy
            "response": response[:200],  # Truncate for privacy
            "model_id": model_id,
            "latency_ms": round(latency_ms, 2),
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "cost_usd": round(total_cost, 6),
            "intent": intent,
            "routing_strategy": routing_strategy,
            "success": success,
            "error": error,
            "guardrail_input_blocked": guardrail_input_blocked,
            "guardrail_output_blocked": guardrail_output_blocked,
            "cache_hit": cache_hit,
            "faq_assisted": faq_assisted
        }
        
        # Push to CloudWatch Logs
        try:
            self.logs.put_log_events(
                logGroupName=self.log_group,
                logStreamName=self.log_stream,
                logEvents=[{
                    'timestamp': timestamp,
                    'message': json.dumps(log_entry)
                }]
            )
        except self.logs.exceptions.ResourceNotFoundException:
            # Log stream might have rotated, recreate
            self._ensure_log_group()
            try:
                self.logs.put_log_events(
                    logGroupName=self.log_group,
                    logStreamName=self.log_stream,
                    logEvents=[{
                        'timestamp': timestamp,
                        'message': json.dumps(log_entry)
                    }]
                )
            except Exception as e:
                print(f"⚠️ Failed to push logs (retry): {e}")
        except Exception as e:
            print(f"⚠️ Failed to push logs to CloudWatch: {e}")
    
    def track_routing_decision(self, intent: str, routing_strategy: str, latency_ms: float):
        """Track routing decisions for analysis"""
        if not self.enabled:
            return
        
        try:
            self.cloudwatch.put_metric_data(
                Namespace=self.namespace,
                MetricData=[
                    {
                        'MetricName': 'RoutingLatency',
                        'Value': latency_ms,
                        'Unit': 'Milliseconds',
                        'Timestamp': datetime.now(),
                        'Dimensions': [
                            {'Name': 'Intent', 'Value': intent},
                            {'Name': 'Strategy', 'Value': routing_strategy}
                        ]
                    }
                ]
            )
        except Exception as e:
            print(f"⚠️ Routing metric error: {e}")
    
    def track_cache_metrics(self, cache_type: str, hit: bool):
        """Track cache hit/miss rate"""
        if not self.enabled:
            return
        
        try:
            metric_name = 'CacheHit' if hit else 'CacheMiss'
            self.cloudwatch.put_metric_data(
                Namespace=self.namespace,
                MetricData=[{
                    'MetricName': metric_name,
                    'Value': 1,
                    'Unit': 'Count',
                    'Timestamp': datetime.now(),
                    'Dimensions': [
                        {'Name': 'CacheType', 'Value': cache_type}
                    ]
                }]
            )
        except Exception as e:
            print(f"⚠️ Cache metric error: {e}")
