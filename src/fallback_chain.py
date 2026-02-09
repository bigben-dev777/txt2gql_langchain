# fallback_chain.py
from typing import Optional, List, Dict, Callable
from dataclasses import dataclass
from enum import Enum
import json

class FallbackStrategy(Enum):
    SIMPLIFY_QUERY = "simplify"
    USE_TEMPLATE = "template"
    HUMAN_HANDOFF = "human"

@dataclass
class FallbackResult:
    strategy_used: FallbackStrategy
    query: Optional[str]
    success: bool
    message: str

class FallbackChain:
    """Progressive fallback strategies for failed queries."""
    
    # Predefined templates for common queries
    TEMPLATES = {
        "list_indexers": """
query {
  indexers(first: 10, orderBy: TOTAL_STAKE_DESC) {
    nodes {
      id
      metadata
      totalStake
      commission
      active
    }
    totalCount
  }
}""",
        "list_delegators": """
query {
  delegators(first: 10) {
    nodes {
      id
      amount
      indexerId
      createdAt
    }
    totalCount
  }
}""",
        "current_era": """
query {
  eras(first: 1, orderBy: START_BLOCK_DESC) {
    nodes {
      id
      startBlock
      endBlock
      totalRewards
    }
  }
}""",
        "indexer_by_id": """
query GetIndexer($id: String!) {
  indexer(id: $id) {
    id
    metadata
    totalStake
    commission
    active
    delegators {
      totalCount
    }
  }
}""",
        "era_rewards": """
query {
  eras(first: 10, orderBy: START_BLOCK_DESC) {
    nodes {
      id
      totalRewards
      indexerRewards
      delegatorRewards
    }
  }
}"""
    }
    
    # Keywords to template mapping
    TEMPLATE_KEYWORDS = {
        "list_indexers": ["indexers", "node operators", "all indexers", "show indexers"],
        "list_delegators": ["delegators", "stakers", "all delegators"],
        "current_era": ["current era", "latest era", "this era", "active era"],
        "indexer_by_id": ["indexer id", "specific indexer", "get indexer"],
        "era_rewards": ["era rewards", "rewards per era", "reward distribution"]
    }
    
    def __init__(self, query_generator, executor):
        self.generator = query_generator
        self.executor = executor
    
    def execute_with_fallback(
        self, 
        user_question: str,
        original_query: str,
        original_error: str
    ) -> FallbackResult:
        """Try fallback strategies in order."""
        
        # Strategy 1: Simplify the query
        simplified_result = self._try_simplify(user_question, original_query)
        if simplified_result.success:
            return simplified_result
        
        # Strategy 2: Match to template
        template_result = self._try_template(user_question)
        if template_result.success:
            return template_result
        
        # Strategy 3: Human handoff
        return FallbackResult(
            strategy_used=FallbackStrategy.HUMAN_HANDOFF,
            query=None,
            success=False,
            message=self._generate_handoff_message(user_question, original_error)
        )
    
    def _try_simplify(self, question: str, original_query: str) -> FallbackResult:
        """Attempt to generate a simpler version of the query."""
        
        simplify_prompt = f"""The following GraphQL query failed. Generate a SIMPLER version that:
1. Removes complex filters
2. Reduces nested queries
3. Uses basic fields only
4. Keeps the core intent

Original question: "{question}"
Failed query:
```graphql
{original_query}

Generate a simpler query that might work:"""
        
        try:
            # Use the generator with a modified prompt
            response = self.generator.client.chat.completions.create(
                model=self.generator.model,
                messages=[
                    {"role": "system", "content": "You simplify GraphQL queries while preserving intent."},
                    {"role": "user", "content": simplify_prompt}
                ],
                temperature=0.1,
                max_tokens=500
            )
            
            simplified_query = self.generator._extract_query(
                response.choices[0].message.content
            )
            
            # Test the simplified query
            result = self.executor.execute(simplified_query)
            
            if result.success:
                return FallbackResult(
                    strategy_used=FallbackStrategy.SIMPLIFY_QUERY,
                    query=simplified_query,
                    success=True,
                    message="Used simplified query"
                )
            
        except Exception as e:
            pass
        
        return FallbackResult(
            strategy_used=FallbackStrategy.SIMPLIFY_QUERY,
            query=None,
            success=False,
            message="Simplification failed"
        )
    
    def _try_template(self, question: str) -> FallbackResult:
        """Match question to predefined template."""
        
        question_lower = question.lower()
        
        best_match = None
        best_score = 0
        
        for template_name, keywords in self.TEMPLATE_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in question_lower)
            if score > best_score:
                best_score = score
                best_match = template_name
        
        if best_match and best_score > 0:
            template_query = self.TEMPLATES[best_match]
            
            # Test the template
            result = self.executor.execute(template_query)
            
            if result.success:
                return FallbackResult(
                    strategy_used=FallbackStrategy.USE_TEMPLATE,
                    query=template_query,
                    success=True,
                    message=f"Used '{best_match}' template"
                )
        
        return FallbackResult(
            strategy_used=FallbackStrategy.USE_TEMPLATE,
            query=None,
            success=False,
            message="No matching template found"
        )
    
    def _generate_handoff_message(self, question: str, error: str) -> str:
        """Generate message for human handoff."""
        
        return f"""I couldn't generate a working query for your question.

**Your question:** {question}

**Issue encountered:** {error}

**Suggestions:**
1. Try rephrasing your question with more specific terms
2. Specify exact field names if you know them
3. Break down complex questions into simpler parts

**Available query types I can help with:**
- List indexers (by stake, commission, status)
- View delegator information
- Check era rewards and statistics
- Look up specific indexers by ID

Would you like to try one of these instead?"""