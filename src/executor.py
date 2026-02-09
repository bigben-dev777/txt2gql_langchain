# executor.py
import requests
import json
from typing import Dict, Tuple, Optional
from dataclasses import dataclass
from datetime import datetime
import hashlib

@dataclass
class ExecutionResult:
    success: bool
    data: Optional[Dict]
    error: Optional[str]
    execution_time_ms: float
    query_hash: str

class QueryExecutor:
    """Execute GraphQL queries against SubQuery Network."""
    
    def __init__(
        self, 
        endpoint: str,
        timeout: int = 30,
        cache_enabled: bool = True
    ):
        self.endpoint = endpoint
        self.timeout = timeout
        self.cache_enabled = cache_enabled
        self._cache: Dict[str, ExecutionResult] = {}
    
    def execute(self, query: str, variables: Dict = None) -> ExecutionResult:
        """Execute a GraphQL query."""
        
        start_time = datetime.now()
        query_hash = self._hash_query(query, variables)
        
        # Check cache
        if self.cache_enabled and query_hash in self._cache:
            cached = self._cache[query_hash]
            # Return cached result with updated timing
            return ExecutionResult(
                success=cached.success,
                data=cached.data,
                error=cached.error,
                execution_time_ms=0,  # Cached
                query_hash=query_hash
            )
        
        try:
            payload = {"query": query}
            if variables:
                payload["variables"] = variables
            
            response = requests.post(
                self.endpoint,
                json=payload,
                headers={"Content-Type": "application/json"},
                timeout=self.timeout
            )
            
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            
            response_data = response.json()
            
            # Check for GraphQL errors
            if "errors" in response_data:
                error_msg = response_data["errors"][0].get("message", "Unknown error")
                result = ExecutionResult(
                    success=False,
                    data=None,
                    error=error_msg,
                    execution_time_ms=execution_time,
                    query_hash=query_hash
                )
            else:
                result = ExecutionResult(
                    success=True,
                    data=response_data.get("data"),
                    error=None,
                    execution_time_ms=execution_time,
                    query_hash=query_hash
                )
            
            # Cache successful results
            if self.cache_enabled and result.success:
                self._cache[query_hash] = result
            
            return result
            
        except requests.exceptions.Timeout:
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            return ExecutionResult(
                success=False,
                data=None,
                error="Query execution timeout",
                execution_time_ms=execution_time,
                query_hash=query_hash
            )
        except requests.exceptions.RequestException as e:
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            return ExecutionResult(
                success=False,
                data=None,
                error=f"Request failed: {str(e)}",
                execution_time_ms=execution_time,
                query_hash=query_hash
            )
        except json.JSONDecodeError:
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            return ExecutionResult(
                success=False,
                data=None,
                error="Invalid JSON response from server",
                execution_time_ms=execution_time,
                query_hash=query_hash
            )
    
    def _hash_query(self, query: str, variables: Dict = None) -> str:
        """Create hash for query caching."""
        content = query + json.dumps(variables or {}, sort_keys=True)
        return hashlib.md5(content.encode()).hexdigest()
    
    def clear_cache(self):
        """Clear the query cache."""
        self._cache.clear()
    
    def validate_syntax(self, query: str) -> Tuple[bool, Optional[str]]:
        """Validate query syntax without executing."""
        
        # Use introspection to validate
        validation_query = f"""
        query {{
          __typename
        }}
        """
        
        # For actual syntax validation, we'd need a GraphQL parser
        # This is a simplified check
        try:
            # Basic structural validation
            if query.count('{') != query.count('}'):
                return False, "Unbalanced braces"
            
            if query.count('(') != query.count(')'):
                return False, "Unbalanced parentheses"
            
            if not query.strip():
                return False, "Empty query"
            
            return True, None
            
        except Exception as e:
            return False, str(e)