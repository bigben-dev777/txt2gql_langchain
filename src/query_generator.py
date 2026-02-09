# query_generator.py
import openai
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
from enum import Enum
import json
import re

class ConfidenceLevel(Enum):
    HIGH = "high"       # > 0.9
    MEDIUM = "medium"   # 0.7 - 0.9
    LOW = "low"         # < 0.7

@dataclass
class GenerationResult:
    query: str
    confidence: float
    confidence_level: ConfidenceLevel
    similar_examples: List[Dict]
    reasoning: Optional[str] = None

class QueryGenerator:
    """Generate GraphQL queries from natural language using RAG."""
    
    def __init__(
        self,
        openai_api_key: str,
        vector_store,  # VectorStore instance
        knowledge_base_path: str = "knowledge_base.json",
        model: str = "gpt-4-turbo"
    ):
        self.client = openai.OpenAI(api_key=openai_api_key)
        self.vector_store = vector_store
        self.model = model
        
        # Load schema knowledge
        with open(knowledge_base_path) as f:
            self.knowledge_base = json.load(f)
        
        self.system_prompt = self._build_system_prompt()
    
    def _build_system_prompt(self) -> str:
        """Build comprehensive system prompt with schema context."""
        
        # Extract key schema info
        entities = list(self.knowledge_base.get("entities", {}).keys())[:15]
        relationships = self.knowledge_base.get("relationships", [])[:10]
        
        return f"""You are a SubQuery Network GraphQL expert. Your task is to convert natural language questions into valid, executable GraphQL queries.

## Schema Overview

### Available Entities
{', '.join(entities)}

### Key Relationships
{json.dumps(relationships, indent=2)}

### Important Notes
- Use `first` and `offset` for pagination
- Use `orderBy` with field names in SCREAMING_SNAKE_CASE (e.g., TOTAL_STAKE_DESC)
- Use `filter` with operators like `equalTo`, `greaterThan`, `contains`
- Nested queries use the relationship field name
- Aggregations available: `sum`, `average`, `count`, `min`, `max`

## Output Requirements
1. Return ONLY the GraphQL query - no explanations
2. Use proper GraphQL syntax
3. Include all necessary fields to answer the question
4. Add pagination (first: 10) for list queries unless user specifies otherwise
5. If unsure about a field name, use the closest match from the schema

## Query Structure Template
```graphql
query {{
  entityName(
    first: 10,
    orderBy: FIELD_NAME_DESC,
    filter: {{ fieldName: {{ equalTo: "value" }} }}
  ) {{
    nodes {{
      id
      fieldName
      relatedEntity {{
        id
        fieldName
      }}
    }}
    totalCount
  }}
}}
```"""

    def _build_few_shot_prompt(
        self, 
        user_question: str, 
        similar_examples: List[Dict]
    ) -> str:
        """Build prompt with retrieved examples."""
        
        examples_text = ""
        for i, ex in enumerate(similar_examples, 1):
            examples_text += f"""
### Example {i} (Similarity: {ex.get('similarity_score', 0):.2f})
**Question:** {ex['natural_language']}
**GraphQL:**
```graphql
{ex['graphql_query']}
"""
        
        return f"""Based on the following similar examples, generate a GraphQL query for the user's question.

## Similar Examples from Knowledge Base
{examples_text}

## User's Question
"{user_question}"

## Your GraphQL Query
Generate the query now. Return ONLY the GraphQL query, no explanations."""

    def generate(
        self, 
        user_question: str,
        top_k_examples: int = 5
    ) -> GenerationResult:
        """Generate GraphQL query for user question."""
        
        # Step 1: Retrieve similar examples
        similar_examples = self.vector_store.search(user_question, top_k=top_k_examples)
        
        # Step 2: Calculate base confidence from similarity scores
        if similar_examples:
            avg_similarity = sum(ex["similarity_score"] for ex in similar_examples) / len(similar_examples)
            max_similarity = max(ex["similarity_score"] for ex in similar_examples)
        else:
            avg_similarity = 0
            max_similarity = 0
        
        # Step 3: Build prompt with examples
        user_prompt = self._build_few_shot_prompt(user_question, similar_examples)
        
        # Step 4: Generate query
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.1,  # Low temperature for consistency
            max_tokens=1000
        )
        
        generated_query = response.choices[0].message.content
        
        # Step 5: Extract and clean query
        generated_query = self._extract_query(generated_query)
        
        # Step 6: Calculate final confidence
        confidence = self._calculate_confidence(
            generated_query, 
            similar_examples,
            max_similarity
        )
        
        # Determine confidence level
        if confidence > 0.9:
            confidence_level = ConfidenceLevel.HIGH
        elif confidence > 0.7:
            confidence_level = ConfidenceLevel.MEDIUM
        else:
            confidence_level = ConfidenceLevel.LOW
        
        return GenerationResult(
            query=generated_query,
            confidence=confidence,
            confidence_level=confidence_level,
            similar_examples=similar_examples
        )
    
    def _extract_query(self, response: str) -> str:
        """Extract GraphQL query from LLM response."""
        
        # Try to extract from code block
        if "```graphql" in response:
            match = re.search(r'```graphql\s*(.*?)\s*```', response, re.DOTALL)
            if match:
                return match.group(1).strip()
        
        if "```" in response:
            match = re.search(r'```\s*(.*?)\s*```', response, re.DOTALL)
            if match:
                return match.group(1).strip()
        
        # If no code block, assume entire response is the query
        # Remove any leading/trailing explanation
        lines = response.strip().split('\n')
        query_lines = []
        in_query = False
        
        for line in lines:
            if line.strip().startswith('query') or line.strip().startswith('{'):
                in_query = True
            if in_query:
                query_lines.append(line)
        
        if query_lines:
            return '\n'.join(query_lines)
        
        return response.strip()
    
    def _calculate_confidence(
        self, 
        query: str, 
        similar_examples: List[Dict],
        max_similarity: float
    ) -> float:
        """Calculate confidence score for generated query."""
        
        confidence = 0.5  # Base confidence
        
        # Factor 1: Similarity to retrieved examples (40% weight)
        confidence += max_similarity * 0.4
        
        # Factor 2: Query syntax validity (30% weight)
        if self._is_valid_graphql_syntax(query):
            confidence += 0.3
        
        # Factor 3: Uses known entities (20% weight)
        known_entities = set(self.knowledge_base.get("entities", {}).keys())
        query_lower = query.lower()
        entity_matches = sum(1 for e in known_entities if e.lower() in query_lower)
        if entity_matches > 0:
            confidence += min(0.2, entity_matches * 0.05)
        
        # Factor 4: Structural similarity to examples (10% weight)
        if similar_examples:
            best_example = similar_examples[0]["graphql_query"]
            structural_sim = self._structural_similarity(query, best_example)
            confidence += structural_sim * 0.1
        
        return min(1.0, confidence)
    
    def _is_valid_graphql_syntax(self, query: str) -> bool:
        """Basic GraphQL syntax validation."""
        
        # Check for balanced braces
        open_braces = query.count('{')
        close_braces = query.count('}')
        if open_braces != close_braces:
            return False
        
        # Check for query keyword or starts with {
        query_stripped = query.strip()
        if not (query_stripped.startswith('query') or query_stripped.startswith('{')):
            return False
        
        # Check for at least one field
        if open_braces < 2:  # Need at least outer + inner braces
            return False
        
        return True
    
    def _structural_similarity(self, query1: str, query2: str) -> float:
        """Calculate structural similarity between two queries."""
        
        # Simple heuristic: compare query structure patterns
        def extract_structure(q):
            # Remove values, keep structure
            q = re.sub(r'"[^"]*"', '""', q)
            q = re.sub(r'\d+', 'N', q)
            q = re.sub(r'\s+', ' ', q)
            return q.lower()
        
        struct1 = extract_structure(query1)
        struct2 = extract_structure(query2)
        
        # Jaccard similarity on tokens
        tokens1 = set(struct1.split())
        tokens2 = set(struct2.split())
        
        if not tokens1 or not tokens2:
            return 0.0
        
        intersection = len(tokens1 & tokens2)
        union = len(tokens1 | tokens2)
        
        return intersection / union if union > 0 else 0.0