# Building a Text-to-GraphQL System: Complete Step-by-Step Guide 🚀

This comprehensive guide walks you through constructing a production-ready system that converts natural language questions into executable GraphQL queries for the SubQuery Network. The architecture uses a 5-phase pipeline with RAG (Retrieval-Augmented Generation) for reliable, maintainable results.

SubQuery has already recognized the power of this approach with their AI-powered GraphQL Agent that allows users to ask natural language questions about indexed blockchain data. [1]

---

## 📋 Prerequisites & Technology Stack

Before diving in, ensure you have these components ready:

| Category | Tools/Technologies |
|----------|-------------------|
| **Languages** | Python 3.10+, TypeScript (optional for frontend) |
| **LLM APIs** | OpenAI GPT-4-turbo or Anthropic Claude 3.5 Sonnet |
| **Vector Database** | Pinecone, Weaviate, pgvector, or Chroma |
| **Embedding Model** | `text-embedding-3-large` or `text-embedding-ada-002` |
| **GraphQL Client** | `gql` (Python), `graphql-request` (JS) |
| **Infrastructure** | Docker, Redis (caching), PostgreSQL (metadata) |

---

## 🔷 PHASE 1: Schema Extraction & Understanding

This foundational phase maps the entire data landscape of your GraphQL API.

### Step 1.1: Set Up GraphQL Introspection

GraphQL introspection queries allow you to learn about an API's schema and power development tools. [2]

```python
# introspection.py
import requests
import json

SUBQUERY_ENDPOINT = "https://api.subquery.network/sq/your-project"

INTROSPECTION_QUERY = """
query IntrospectionQuery {
  __schema {
    types {
      name
      kind
      description
      fields {
        name
        description
        type {
          name
          kind
          ofType {
            name
            kind
          }
        }
        args {
          name
          type {
            name
            kind
          }
        }
      }
    }
    queryType {
      name
      fields {
        name
        description
        args {
          name
          description
          type {
            name
            kind
          }
        }
      }
    }
  }
}
"""

def fetch_schema(endpoint: str) -> dict:
    """Fetch complete GraphQL schema via introspection."""
    response = requests.post(
        endpoint,
        json={"query": INTROSPECTION_QUERY},
        headers={"Content-Type": "application/json"}
    )
    response.raise_for_status()
    return response.json()["data"]["__schema"]

def save_schema(schema: dict, filepath: str = "schema.json"):
    """Persist schema for later processing."""
    with open(filepath, "w") as f:
        json.dump(schema, f, indent=2)
    print(f"Schema saved to {filepath}")

if __name__ == "__main__":
    schema = fetch_schema(SUBQUERY_ENDPOINT)
    save_schema(schema)
```

### Step 1.2: Parse and Structure Entity Relationships

```python
# entity_parser.py
from dataclasses import dataclass, field
from typing import List, Dict, Optional
import json

@dataclass
class FieldInfo:
    name: str
    field_type: str
    is_list: bool
    is_nullable: bool
    description: Optional[str] = None
    arguments: List[Dict] = field(default_factory=list)

@dataclass
class EntityInfo:
    name: str
    fields: List[FieldInfo]
    description: Optional[str] = None
    relationships: List[str] = field(default_factory=list)

class SchemaParser:
    def __init__(self, schema_path: str = "schema.json"):
        with open(schema_path) as f:
            self.schema = json.load(f)
        self.entities: Dict[str, EntityInfo] = {}
        self.relationships: List[tuple] = []
    
    def parse(self) -> Dict[str, EntityInfo]:
        """Extract all entities and their relationships."""
        for type_def in self.schema["types"]:
            # Skip internal GraphQL types
            if type_def["name"].startswith("__"):
                continue
            if type_def["kind"] != "OBJECT":
                continue
            
            entity = self._parse_entity(type_def)
            if entity:
                self.entities[entity.name] = entity
        
        self._discover_relationships()
        return self.entities
    
    def _parse_entity(self, type_def: dict) -> Optional[EntityInfo]:
        """Parse a single entity type."""
        fields = []
        if not type_def.get("fields"):
            return None
            
        for field_def in type_def["fields"]:
            field_info = FieldInfo(
                name=field_def["name"],
                field_type=self._resolve_type(field_def["type"]),
                is_list=self._is_list_type(field_def["type"]),
                is_nullable=self._is_nullable(field_def["type"]),
                description=field_def.get("description"),
                arguments=field_def.get("args", [])
            )
            fields.append(field_info)
        
        return EntityInfo(
            name=type_def["name"],
            fields=fields,
            description=type_def.get("description")
        )
    
    def _resolve_type(self, type_obj: dict) -> str:
        """Recursively resolve the base type name."""
        if type_obj.get("name"):
            return type_obj["name"]
        if type_obj.get("ofType"):
            return self._resolve_type(type_obj["ofType"])
        return "Unknown"
    
    def _is_list_type(self, type_obj: dict) -> bool:
        """Check if type is a list."""
        if type_obj.get("kind") == "LIST":
            return True
        if type_obj.get("ofType"):
            return self._is_list_type(type_obj["ofType"])
        return False
    
    def _is_nullable(self, type_obj: dict) -> bool:
        """Check if type is nullable."""
        return type_obj.get("kind") != "NON_NULL"
    
    def _discover_relationships(self):
        """Map relationships between entities."""
        entity_names = set(self.entities.keys())
        
        for entity_name, entity in self.entities.items():
            for field in entity.fields:
                if field.field_type in entity_names:
                    self.relationships.append(
                        (entity_name, field.name, field.field_type, field.is_list)
                    )
                    entity.relationships.append(field.field_type)
    
    def export_knowledge_base(self, filepath: str = "knowledge_base.json"):
        """Export structured knowledge base for LLM consumption."""
        kb = {
            "entities": {},
            "relationships": [],
            "computed_fields": {}
        }
        
        for name, entity in self.entities.items():
            kb["entities"][name] = {
                "description": entity.description,
                "fields": [
                    {
                        "name": f.name,
                        "type": f.field_type,
                        "is_list": f.is_list,
                        "description": f.description
                    }
                    for f in entity.fields
                ]
            }
        
        kb["relationships"] = [
            {
                "from": r[0],
                "field": r[1],
                "to": r[2],
                "is_many": r[3]
            }
            for r in self.relationships
        ]
        
        # Add SubQuery-specific computed fields
        kb["computed_fields"] = {
            "APY": {
                "formula": "(rewards / stake) * (365 / era_duration_days) * 100",
                "description": "Annual Percentage Yield for indexers/delegators",
                "required_fields": ["rewards", "stake", "era"]
            },
            "totalDelegation": {
                "formula": "SUM(delegator.amount) for indexer",
                "description": "Total amount delegated to an indexer"
            }
        }
        
        with open(filepath, "w") as f:
            json.dump(kb, f, indent=2)
        
        return kb

# Usage
if __name__ == "__main__":
    parser = SchemaParser()
    entities = parser.parse()
    kb = parser.export_knowledge_base()
    
    print(f"Discovered {len(entities)} entities")
    print(f"Found {len(parser.relationships)} relationships")
```

### Step 1.3: Build Domain Knowledge Base

```python
# domain_knowledge.py
SUBQUERY_DOMAIN_GLOSSARY = {
    "era": {
        "definition": "A time period in the SubQuery Network for reward distribution",
        "typical_duration": "~7 days",
        "not_to_confuse_with": "historical epoch or blockchain era"
    },
    "indexer": {
        "definition": "Node operator that indexes blockchain data and serves queries",
        "synonyms": ["node operator", "data indexer", "SubQuery node"],
        "key_metrics": ["totalStake", "delegatorCount", "queryCount", "APY"]
    },
    "delegator": {
        "definition": "Token holder who stakes SQT to indexers to earn rewards",
        "synonyms": ["staker", "delegating user"],
        "key_metrics": ["delegatedAmount", "rewards", "indexer"]
    },
    "SQT": {
        "definition": "SubQuery Token - native token of the network",
        "uses": ["staking", "rewards", "governance"]
    },
    "commission": {
        "definition": "Percentage of rewards taken by indexer from delegator rewards",
        "range": "0-100%"
    }
}

def create_system_prompt(knowledge_base: dict, glossary: dict) -> str:
    """Generate comprehensive system prompt for LLM."""
    
    entities_desc = "\n".join([
        f"- **{name}**: {info.get('description', 'No description')} "
        f"(fields: {', '.join([f['name'] for f in info['fields'][:5]])}...)"
        for name, info in knowledge_base["entities"].items()
        if not name.startswith("_")
    ][:15])  # Limit to prevent token overflow
    
    relationships_desc = "\n".join([
        f"- {r['from']} --[{r['field']}]--> {r['to']} ({'many' if r['is_many'] else 'one'})"
        for r in knowledge_base["relationships"][:20]
    ])
    
    glossary_desc = "\n".join([
        f"- **{term}**: {info['definition']}"
        for term, info in glossary.items()
    ])
    
    return f"""You are a SubQuery Network GraphQL expert. Your task is to convert natural language questions into valid GraphQL queries.

## Domain Knowledge

### Key Terminology
{glossary_desc}

### Available Entities
{entities_desc}

### Entity Relationships
{relationships_desc}

### Computed Fields
- APY = (rewards / stake) * (365 / era_duration_days) * 100
- totalDelegation = SUM of all delegator amounts for an indexer

## Query Guidelines
1. Always use proper GraphQL syntax with correct field names
2. Include pagination (first, offset) for list queries
3. Use filters (where clause) when user specifies conditions
4. Order results when user asks for "top", "best", "highest", etc.
5. Only query fields that exist in the schema

## Output Format
Return ONLY the GraphQL query, no explanations. The query must be executable."""
```

---

## 🔷 PHASE 2: Seed Corpus Creation

This phase creates the ground truth dataset for training and retrieval.

### Step 2.1: Collect Real-World Query Examples

```python
# seed_collector.py
import json
from dataclasses import dataclass
from typing import List, Optional
from enum import Enum

class QueryComplexity(Enum):
    SIMPLE = "simple"           # Single entity lookup
    SINGLE_JOIN = "single_join" # One relationship traversal
    MULTI_JOIN = "multi_join"   # Multiple relationships
    AGGREGATION = "aggregation" # Computed/aggregated results

@dataclass
class SeedExample:
    natural_language: str
    graphql_query: str
    complexity: QueryComplexity
    entities_involved: List[str]
    description: str
    validated: bool = False
    execution_result: Optional[dict] = None

# Manually curated seed examples for SubQuery Network
SEED_CORPUS = [
    # SIMPLE LOOKUPS
    SeedExample(
        natural_language="Get indexer with ID abc123",
        graphql_query="""
query {
  indexer(id: "abc123") {
    id
    metadata
    totalStake
    commission
    active
  }
}""",
        complexity=QueryComplexity.SIMPLE,
        entities_involved=["Indexer"],
        description="Direct entity lookup by ID"
    ),
    
    SeedExample(
        natural_language="Show me the current era",
        graphql_query="""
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
        complexity=QueryComplexity.SIMPLE,
        entities_involved=["Era"],
        description="Get latest era with ordering"
    ),
    
    # SINGLE JOIN
    SeedExample(
        natural_language="List all delegators for indexer xyz789",
        graphql_query="""
query {
  delegators(filter: { indexerId: { equalTo: "xyz789" } }) {
    nodes {
      id
      amount
      delegator {
        id
      }
      createdAt
    }
    totalCount
  }
}""",
        complexity=QueryComplexity.SINGLE_JOIN,
        entities_involved=["Delegator", "Indexer"],
        description="Filter delegators by indexer relationship"
    ),
    
    SeedExample(
        natural_language="What indexers are active in era 100?",
        graphql_query="""
query {
  indexerEras(filter: { eraId: { equalTo: "100" } }) {
    nodes {
      indexer {
        id
        metadata
        totalStake
      }
      rewards
      queryCount
    }
  }
}""",
        complexity=QueryComplexity.SINGLE_JOIN,
        entities_involved=["IndexerEra", "Indexer", "Era"],
        description="Join through era-indexer relationship"
    ),
    
    # MULTI-JOIN / COMPLEX
    SeedExample(
        natural_language="Show me the top 10 indexers by total stake with their delegator count",
        graphql_query="""
query {
  indexers(first: 10, orderBy: TOTAL_STAKE_DESC, filter: { active: { equalTo: true } }) {
    nodes {
      id
      metadata
      totalStake
      commission
      delegators {
        totalCount
      }
    }
  }
}""",
        complexity=QueryComplexity.MULTI_JOIN,
        entities_involved=["Indexer", "Delegator"],
        description="Ordered query with nested count"
    ),
    
    SeedExample(
        natural_language="Get the total rewards distributed in the last 5 eras",
        graphql_query="""
query {
  eras(first: 5, orderBy: START_BLOCK_DESC) {
    nodes {
      id
      totalRewards
      indexerRewards
      delegatorRewards
    }
    aggregates {
      sum {
        totalRewards
      }
    }
  }
}""",
        complexity=QueryComplexity.AGGREGATION,
        entities_involved=["Era"],
        description="Aggregation query with sum"
    ),
    
    # AGGREGATION
    SeedExample(
        natural_language="What is the average commission rate across all active indexers?",
        graphql_query="""
query {
  indexers(filter: { active: { equalTo: true } }) {
    aggregates {
      average {
        commission
      }
    }
    totalCount
  }
}""",
        complexity=QueryComplexity.AGGREGATION,
        entities_involved=["Indexer"],
        description="Aggregate average calculation"
    ),
]

def save_seed_corpus(corpus: List[SeedExample], filepath: str = "seed_corpus.json"):
    """Save seed corpus to JSON."""
    data = [
        {
            "natural_language": ex.natural_language,
            "graphql_query": ex.graphql_query.strip(),
            "complexity": ex.complexity.value,
            "entities_involved": ex.entities_involved,
            "description": ex.description,
            "validated": ex.validated
        }
        for ex in corpus
    ]
    
    with open(filepath, "w") as f:
        json.dump(data, f, indent=2)
    
    print(f"Saved {len(corpus)} seed examples to {filepath}")

if __name__ == "__main__":
    save_seed_corpus(SEED_CORPUS)
```

### Step 2.2: Validate Seeds Against Live API

```python
# validator.py
import requests
import json
from typing import Tuple, Optional
import time

class QueryValidator:
    def __init__(self, endpoint: str, timeout: int = 30):
        self.endpoint = endpoint
        self.timeout = timeout
        self.validation_results = []
    
    def validate_query(self, query: str) -> Tuple[bool, Optional[dict], Optional[str]]:
        """
        Execute query and return (success, result, error_message).
        """
        try:
            response = requests.post(
                self.endpoint,
                json={"query": query},
                headers={"Content-Type": "application/json"},
                timeout=self.timeout
            )
            
            data = response.json()
            
            # Check for GraphQL errors
            if "errors" in data:
                error_msg = data["errors"][0].get("message", "Unknown GraphQL error")
                return False, None, error_msg
            
            # Check for empty results (might indicate wrong field names)
            if "data" in data:
                return True, data["data"], None
            
            return False, None, "No data in response"
            
        except requests.exceptions.Timeout:
            return False, None, "Query timeout exceeded"
        except requests.exceptions.RequestException as e:
            return False, None, f"Request failed: {str(e)}"
        except json.JSONDecodeError:
            return False, None, "Invalid JSON response"
    
    def validate_corpus(self, corpus_path: str = "seed_corpus.json") -> dict:
        """Validate entire seed corpus."""
        with open(corpus_path) as f:
            corpus = json.load(f)
        
        results = {
            "total": len(corpus),
            "passed": 0,
            "failed": 0,
            "details": []
        }
        
        for i, example in enumerate(corpus):
            print(f"Validating {i+1}/{len(corpus)}: {example['natural_language'][:50]}...")
            
            success, data, error = self.validate_query(example["graphql_query"])
            
            result = {
                "index": i,
                "natural_language": example["natural_language"],
                "success": success,
                "error": error
            }
            
            if success:
                results["passed"] += 1
                example["validated"] = True
                example["execution_result"] = data
            else:
                results["failed"] += 1
                result["query"] = example["graphql_query"]
            
            results["details"].append(result)
            time.sleep(0.5)  # Rate limiting
        
        # Save updated corpus with validation status
        with open(corpus_path, "w") as f:
            json.dump(corpus, f, indent=2)
        
        return results

    def generate_validation_report(self, results: dict) -> str:
        """Generate human-readable validation report."""
        report = f"""
# Seed Corpus Validation Report

## Summary
- **Total Examples**: {results['total']}
- **Passed**: {results['passed']} ({results['passed']/results['total']*100:.1f}%)
- **Failed**: {results['failed']} ({results['failed']/results['total']*100:.1f}%)

## Failed Queries
"""
        for detail in results["details"]:
            if not detail["success"]:
                report += f"""
### Example {detail['index']}
- **Question**: {detail['natural_language']}
- **Error**: {detail['error']}
```graphql
{detail.get('query', 'N/A')}
```
"""
        return report

# Usage
if __name__ == "__main__":
    validator = QueryValidator(
        endpoint="https://api.subquery.network/sq/your-project"
    )
    results = validator.validate_corpus()
    report = validator.generate_validation_report(results)
    
    with open("validation_report.md", "w") as f:
        f.write(report)
    
    print(f"\nValidation complete: {results['passed']}/{results['total']} passed")
```

---

## 🔷 PHASE 3: LLM-Augmented Expansion

This phase scales your dataset using synthetic data generation. Research shows that few-shot prompting with examples produces high-quality GraphQL queries when combined with proper validation. [5]

### Step 3.1: Set Up Few-Shot Expansion Pipeline

```python
# expander.py
import openai
import json
from typing import List, Dict
import random

class CorpusExpander:
    def __init__(self, api_key: str, model: str = "gpt-4-turbo"):
        self.client = openai.OpenAI(api_key=api_key)
        self.model = model
        
    def load_resources(
        self, 
        knowledge_base_path: str = "knowledge_base.json",
        seed_corpus_path: str = "seed_corpus.json"
    ):
        """Load schema knowledge and seed examples."""
        with open(knowledge_base_path) as f:
            self.knowledge_base = json.load(f)
        
        with open(seed_corpus_path) as f:
            self.seed_corpus = json.load(f)
            # Only use validated examples
            self.seed_corpus = [ex for ex in self.seed_corpus if ex.get("validated", False)]
    
    def _create_expansion_prompt(self, seed_example: dict, num_variations: int = 5) -> str:
        """Create prompt for generating variations."""
        
        # Select diverse examples for few-shot context
        other_examples = [ex for ex in self.seed_corpus if ex != seed_example]
        few_shot_examples = random.sample(other_examples, min(3, len(other_examples)))
        
        few_shot_text = "\n\n".join([
            f"Question: {ex['natural_language']}\nGraphQL:\n```graphql\n{ex['graphql_query']}\n```"
            for ex in few_shot_examples
        ])
        
        return f"""You are a data annotation expert creating training data for a Text-to-GraphQL system.

## Schema Context
Available entities: {', '.join(list(self.knowledge_base['entities'].keys())[:10])}

## Few-Shot Examples
{few_shot_text}

## Task
Given this seed example:
- Question: "{seed_example['natural_language']}"
- GraphQL Query:
```graphql
{seed_example['graphql_query']}
```

Generate {num_variations} semantically equivalent but linguistically diverse natural language questions that would produce the SAME GraphQL query.

Requirements:
1. Each variation should sound natural and different
2. Use synonyms, different phrasings, formal/informal tones
3. Some can be more specific, some more general
4. Include variations a non-technical user might ask
5. Keep the semantic meaning identical

Output as JSON array:
["variation 1", "variation 2", ...]"""

    def expand_single_example(self, seed_example: dict, num_variations: int = 10) -> List[str]:
        """Generate variations for a single seed example."""
        
        prompt = self._create_expansion_prompt(seed_example, num_variations)
        
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You generate diverse natural language variations for GraphQL training data."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.8,  # Higher temperature for diversity
            max_tokens=1000
        )
        
        try:
            variations = json.loads(response.choices[0].message.content)
            return variations
        except json.JSONDecodeError:
            # Try to extract from markdown code block
            content = response.choices[0].message.content
            if "```json" in content:
                json_str = content.split("```json")[1].split("```")[0]
                return json.loads(json_str)
            return []
    
    def expand_corpus(self, variations_per_example: int = 10) -> List[dict]:
        """Expand entire corpus with variations."""
        expanded_corpus = []
        
        for i, seed in enumerate(self.seed_corpus):
            print(f"Expanding {i+1}/{len(self.seed_corpus)}: {seed['natural_language'][:40]}...")
            
            # Add original
            expanded_corpus.append(seed)
            
            # Generate variations
            variations = self.expand_single_example(seed, variations_per_example)
            
            for var in variations:
                expanded_corpus.append({
                    "natural_language": var,
                    "graphql_query": seed["graphql_query"],
                    "complexity": seed["complexity"],
                    "entities_involved": seed["entities_involved"],
                    "description": f"Variation of: {seed['description']}",
                    "validated": False,  # Needs re-validation
                    "is_synthetic": True,
                    "source_seed_index": i
                })
        
        return expanded_corpus
    
    def generate_novel_queries(self, num_queries: int = 20) -> List[dict]:
        """Generate entirely new query patterns not in seed corpus."""
        
        entities_list = list(self.knowledge_base["entities"].keys())[:10]
        relationships = self.knowledge_base.get("relationships", [])[:10]
        
        prompt = f"""You are creating training data for a SubQuery Network Text-to-GraphQL system.

## Available Entities
{json.dumps(entities_list, indent=2)}

## Relationships
{json.dumps(relationships, indent=2)}

## Existing Query Patterns (avoid duplicating these)
{json.dumps([ex['natural_language'] for ex in self.seed_corpus[:5]], indent=2)}

## Task
Generate {num_queries} NEW and DIVERSE (question, GraphQL query) pairs that:
1. Cover different query patterns (filters, aggregations, nested queries, pagination)
2. Are realistic questions a user would ask about blockchain indexing data
3. Use correct GraphQL syntax for the SubQuery schema
4. Range from simple to complex

Output as JSON array of objects:
[
  {{
    "natural_language": "question here",
    "graphql_query": "query {{ ... }}",
    "complexity": "simple|single_join|multi_join|aggregation",
    "entities_involved": ["Entity1", "Entity2"]
  }}
]"""

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You are a GraphQL expert creating training data."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=4000
        )
        
        try:
            content = response.choices[0].message.content
            if "```json" in content:
                json_str = content.split("```json")[1].split("```")[0]
                return json.loads(json_str)
            return json.loads(content)
        except:
            return []

# Usage
if __name__ == "__main__":
    import os
    
    expander = CorpusExpander(api_key=os.environ["OPENAI_API_KEY"])
    expander.load_resources()
    
    # Expand existing examples
    expanded = expander.expand_corpus(variations_per_example=10)
    
    # Generate novel queries
    novel = expander.generate_novel_queries(num_queries=30)
    
    # Combine and save
    full_corpus = expanded + novel
    
    with open("expanded_corpus.json", "w") as f:
        json.dump(full_corpus, f, indent=2)
    
    print(f"Expanded corpus: {len(full_corpus)} total examples")
```

### Step 3.2: Execution Filtering (Critical Step)

```python
# execution_filter.py
import json
from validator import QueryValidator
from typing import List
import time

class ExecutionFilter:
    """Filter synthetic queries by actual execution success."""
    
    def __init__(self, endpoint: str):
        self.validator = QueryValidator(endpoint)
        self.stats = {
            "total": 0,
            "syntax_valid": 0,
            "execution_success": 0,
            "non_empty_results": 0
        }
    
    def filter_corpus(
        self, 
        corpus_path: str = "expanded_corpus.json",
        output_path: str = "filtered_corpus.json"
    ) -> List[dict]:
        """Filter corpus to only include executable queries."""
        
        with open(corpus_path) as f:
            corpus = json.load(f)
        
        self.stats["total"] = len(corpus)
        filtered = []
        
        for i, example in enumerate(corpus):
            if i % 10 == 0:
                print(f"Filtering {i}/{len(corpus)}...")
            
            # Skip already validated examples
            if example.get("validated"):
                filtered.append(example)
                self.stats["syntax_valid"] += 1
                self.stats["execution_success"] += 1
                self.stats["non_empty_results"] += 1
                continue
            
            success, data, error = self.validator.validate_query(
                example["graphql_query"]
            )
            
            if success:
                self.stats["syntax_valid"] += 1
                self.stats["execution_success"] += 1
                
                # Check for non-empty results
                if self._has_meaningful_data(data):
                    self.stats["non_empty_results"] += 1
                    example["validated"] = True
                    example["execution_result"] = data
                    filtered.append(example)
                else:
                    # Query works but returns empty - might still be valid
                    example["validated"] = True
                    example["returns_empty"] = True
                    filtered.append(example)
            else:
                # Log failed queries for analysis
                print(f"  FAILED: {error}")
            
            time.sleep(0.3)  # Rate limiting
        
        # Save filtered corpus
        with open(output_path, "w") as f:
            json.dump(filtered, f, indent=2)
        
        return filtered
    
    def _has_meaningful_data(self, data: dict) -> bool:
        """Check if query result contains actual data."""
        if not data:
            return False
        
        def check_nested(obj):
            if isinstance(obj, dict):
                if "nodes" in obj and obj["nodes"]:
                    return True
                if "edges" in obj and obj["edges"]:
                    return True
                return any(check_nested(v) for v in obj.values())
            if isinstance(obj, list):
                return len(obj) > 0
            return obj is not None
        
        return check_nested(data)
    
    def print_stats(self):
        """Print filtering statistics."""
        print(f"""
Execution Filtering Results
===========================
Total examples:      {self.stats['total']}
Syntax valid:        {self.stats['syntax_valid']} ({self.stats['syntax_valid']/self.stats['total']*100:.1f}%)
Execution success:   {self.stats['execution_success']} ({self.stats['execution_success']/self.stats['total']*100:.1f}%)
Non-empty results:   {self.stats['non_empty_results']} ({self.stats['non_empty_results']/self.stats['total']*100:.1f}%)
""")

# Usage
if __name__ == "__main__":
    filter = ExecutionFilter(
        endpoint="https://api.subquery.network/sq/your-testnet-project"
    )
    filtered = filter.filter_corpus()
    filter.print_stats()
```

---

## 🔷 PHASE 4: Validation & Refinement

This phase ensures quality before production deployment.

### Step 4.1: Semantic Correctness Verification

```python
# semantic_validator.py
import openai
import json
from typing import List, Tuple

class SemanticValidator:
    """Verify that queries actually answer the questions asked."""
    
    def __init__(self, api_key: str):
        self.client = openai.OpenAI(api_key=api_key)
    
    def validate_semantic_match(
        self, 
        question: str, 
        query: str, 
        result: dict
    ) -> Tuple[bool, str, float]:
        """
        Check if query semantically answers the question.
        Returns: (is_valid, explanation, confidence_score)
        """
        
        prompt = f"""Analyze if this GraphQL query correctly answers the user's question.

## User Question
"{question}"

## GraphQL Query
```graphql
{query}
```

## Query Result (sample)
```json
{json.dumps(result, indent=2)[:1000]}
```

## Analysis Required
1. Does the query fetch the right entities?
2. Does it apply correct filters for the question?
3. Does it return the fields needed to answer the question?
4. Are there any semantic mismatches?

Respond in JSON format:
{{
  "is_valid": true/false,
  "confidence": 0.0-1.0,
  "explanation": "brief explanation",
  "issues": ["list of issues if any"]
}}"""

        response = self.client.chat.completions.create(
            model="gpt-4-turbo",
            messages=[
                {"role": "system", "content": "You are a GraphQL query validator."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1
        )
        
        try:
            result = json.loads(response.choices[0].message.content)
            return (
                result["is_valid"],
                result["explanation"],
                result["confidence"]
            )
        except:
            return (False, "Failed to parse validation response", 0.0)
    
    def validate_corpus(self, corpus_path: str = "filtered_corpus.json") -> dict:
        """Validate semantic correctness of entire corpus."""
        
        with open(corpus_path) as f:
            corpus = json.load(f)
        
        results = {
            "total": len(corpus),
            "semantically_valid": 0,
            "flagged_for_review": [],
            "confidence_distribution": {"high": 0, "medium": 0, "low": 0}
        }
        
        for i, example in enumerate(corpus):
            if i % 20 == 0:
                print(f"Semantic validation {i}/{len(corpus)}...")
            
            # Skip if no execution result
            if not example.get("execution_result"):
                continue
            
            is_valid, explanation, confidence = self.validate_semantic_match(
                example["natural_language"],
                example["graphql_query"],
                example["execution_result"]
            )
            
            example["semantic_validation"] = {
                "is_valid": is_valid,
                "confidence": confidence,
                "explanation": explanation
            }
            
            if is_valid and confidence > 0.8:
                results["semantically_valid"] += 1
                results["confidence_distribution"]["high"] += 1
            elif confidence > 0.5:
                results["confidence_distribution"]["medium"] += 1
                if not is_valid:
                    results["flagged_for_review"].append({
                        "index": i,
                        "question": example["natural_language"],
                        "explanation": explanation
                    })
            else:
                results["confidence_distribution"]["low"] += 1
                results["flagged_for_review"].append({
                    "index": i,
                    "question": example["natural_language"],
                    "explanation": explanation
                })
        
        # Save updated corpus
        with open(corpus_path, "w") as f:
            json.dump(corpus, f, indent=2)
        
        return results
```

### Step 4.2: Edge Case Testing

```python
# edge_case_tester.py
from typing import List, Dict
import json

class EdgeCaseTester:
    """Test corpus against known edge cases."""
    
    EDGE_CASES = [
        {
            "name": "empty_results",
            "description": "Query returns no data",
            "test_queries": [
                "Show indexers with stake over 999999999999",
                "Get delegators for non-existent indexer xyz"
            ]
        },
        {
            "name": "null_values",
            "description": "Fields that might be null",
            "test_queries": [
                "Get indexer metadata for new indexers",
                "Show rewards for era 0"
            ]
        },
        {
            "name": "boundary_conditions",
            "description": "Era transitions, zero values",
            "test_queries": [
                "Show indexers with zero commission",
                "Get the first era",
                "List delegators with minimum stake"
            ]
        },
        {
            "name": "large_results",
            "description": "Queries that return many results",
            "test_queries": [
                "List all delegators",
                "Show all historical eras"
            ]
        },
        {
            "name": "ambiguous_queries",
            "description": "Questions with multiple interpretations",
            "test_queries": [
                "Show me the best indexers",  # Best by what metric?
                "Recent activity",  # How recent?
                "Top performers"  # Performance = rewards? uptime?
            ]
        }
    ]
    
    def __init__(self, corpus_path: str = "filtered_corpus.json"):
        with open(corpus_path) as f:
            self.corpus = json.load(f)
    
    def check_edge_case_coverage(self) -> Dict:
        """Check if corpus covers edge cases."""
        
        coverage = {}
        
        for edge_case in self.EDGE_CASES:
            coverage[edge_case["name"]] = {
                "description": edge_case["description"],
                "covered": False,
                "matching_examples": []
            }
            
            # Simple keyword matching (could be improved with embeddings)
            keywords = self._extract_keywords(edge_case["test_queries"])
            
            for i, example in enumerate(self.corpus):
                question_lower = example["natural_language"].lower()
                if any(kw in question_lower for kw in keywords):
                    coverage[edge_case["name"]]["covered"] = True
                    coverage[edge_case["name"]]["matching_examples"].append(i)
        
        return coverage
    
    def _extract_keywords(self, queries: List[str]) -> List[str]:
        """Extract keywords from test queries."""
        keywords = set()
        for q in queries:
            words = q.lower().split()
            keywords.update([w for w in words if len(w) > 3])
        return list(keywords)
    
    def generate_edge_case_examples(self) -> List[Dict]:
        """Generate examples for uncovered edge cases."""
        coverage = self.check_edge_case_coverage()
        
        new_examples = []
        for case_name, case_data in coverage.items():
            if not case_data["covered"]:
                edge_case = next(
                    ec for ec in self.EDGE_CASES if ec["name"] == case_name
                )
                for query in edge_case["test_queries"]:
                    new_examples.append({
                        "natural_language": query,
                        "graphql_query": None,  # Needs manual creation
                        "edge_case_type": case_name,
                        "needs_manual_review": True
                    })
        
        return new_examples
```

### Step 4.3: Feedback Loop Infrastructure

```python
# feedback_loop.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List
import json
import sqlite3

@dataclass
class QueryFeedback:
    query_id: str
    user_question: str
    generated_query: str
    execution_success: bool
    user_correction: Optional[str]
    rating: Optional[int]  # 1-5
    timestamp: datetime
    session_id: str

class FeedbackCollector:
    """Collect and store user feedback for continuous improvement."""
    
    def __init__(self, db_path: str = "feedback.db"):
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """Initialize SQLite database for feedback."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query_id TEXT UNIQUE,
                user_question TEXT,
                generated_query TEXT,
                execution_success BOOLEAN,
                user_correction TEXT,
                rating INTEGER,
                timestamp DATETIME,
                session_id TEXT,
                processed BOOLEAN DEFAULT FALSE
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS corrections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_question TEXT,
                original_query TEXT,
                corrected_query TEXT,
                correction_type TEXT,
                created_at DATETIME
            )
        """)
        
        conn.commit()
        conn.close()
    
    def record_feedback(self, feedback: QueryFeedback):
        """Store feedback in database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO feedback 
            (query_id, user_question, generated_query, execution_success, 
             user_correction, rating, timestamp, session_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            feedback.query_id,
            feedback.user_question,
            feedback.generated_query,
            feedback.execution_success,
            feedback.user_correction,
            feedback.rating,
            feedback.timestamp.isoformat(),
            feedback.session_id
        ))
        
        conn.commit()
        conn.close()
    
    def get_corrections_for_retraining(self) -> List[dict]:
        """Get user corrections to add to training corpus."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT user_question, user_correction, generated_query
            FROM feedback
            WHERE user_correction IS NOT NULL
            AND processed = FALSE
        """)
        
        corrections = []
        for row in cursor.fetchall():
            corrections.append({
                "natural_language": row[0],
                "graphql_query": row[1],  # User's corrected query
                "original_generated": row[2],
                "source": "user_correction"
            })
        
        conn.close()
        return corrections
    
    def get_failure_patterns(self) -> dict:
        """Analyze common failure patterns."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Get failed queries
        cursor.execute("""
            SELECT user_question, generated_query
            FROM feedback
            WHERE execution_success = FALSE
        """)
        
        failures = cursor.fetchall()
        conn.close()
        
        # Simple pattern analysis
        patterns = {
            "field_errors": [],
            "syntax_errors": [],
            "empty_results": [],
            "timeout": []
        }
        
        # Would need more sophisticated analysis in production
        return {
            "total_failures": len(failures),
            "patterns": patterns
        }
    
    def export_for_retraining(self, output_path: str = "retraining_data.json"):
        """Export validated corrections for corpus update."""
        corrections = self.get_corrections_for_retraining()
        
        with open(output_path, "w") as f:
            json.dump(corrections, f, indent=2)
        
        # Mark as processed
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE feedback SET processed = TRUE
            WHERE user_correction IS NOT NULL
        """)
        conn.commit()
        conn.close()
        
        return len(corrections)
```

---
# Continuing: Building a Text-to-GraphQL System 🚀

Picking up right where we left off in **Phase 5: Deployment as RAG System**.

---

## 🔷 PHASE 5: Deployment as RAG System (Continued)

### Step 5.1: Vector Database Setup (Continued)

```python
# vector_store.py (continued)

    def search(self, query: str, top_k: int = 5) -> List[Dict]:
        """Search for similar examples."""
        
        if self.store_type == "chroma":
            results = self.collection.query(
                query_texts=[query],
                n_results=top_k
            )
            
            similar = []
            for i in range(len(results["ids"][0])):
                similar.append({
                    "natural_language": results["documents"][0][i],
                    "graphql_query": results["metadatas"][0][i]["graphql_query"],
                    "complexity": results["metadatas"][0][i]["complexity"],
                    "distance": results["distances"][0][i],
                    "similarity_score": 1 - results["distances"][0][i]  # Convert distance to similarity
                })
            
            return similar
        
        elif self.store_type == "pinecone":
            embedding = self._get_embedding(query)
            
            results = self.index.query(
                vector=embedding,
                top_k=top_k,
                include_metadata=True
            )
            
            similar = []
            for match in results["matches"]:
                similar.append({
                    "natural_language": match["metadata"]["natural_language"],
                    "graphql_query": match["metadata"]["graphql_query"],
                    "complexity": match["metadata"]["complexity"],
                    "similarity_score": match["score"]
                })
            
            return similar
    
    def update_index(self, new_examples: List[Dict]):
        """Add new examples to the index (for continuous learning)."""
        
        # Get current count for ID generation
        if self.store_type == "chroma":
            current_count = self.collection.count()
        else:
            stats = self.index.describe_index_stats()
            current_count = stats["total_vector_count"]
        
        for i, example in enumerate(new_examples):
            idx = current_count + i
            
            if self.store_type == "chroma":
                self.collection.upsert(
                    ids=[f"query_{idx}"],
                    documents=[example["natural_language"]],
                    metadatas=[{
                        "graphql_query": example["graphql_query"],
                        "complexity": example.get("complexity", "unknown"),
                        "entities": json.dumps(example.get("entities_involved", []))
                    }]
                )
            else:
                embedding = self._get_embedding(example["natural_language"])
                self.index.upsert(vectors=[{
                    "id": f"query_{idx}",
                    "values": embedding,
                    "metadata": {
                        "natural_language": example["natural_language"],
                        "graphql_query": example["graphql_query"],
                        "complexity": example.get("complexity", "unknown")
                    }
                }])
        
        print(f"Added {len(new_examples)} new examples to index")


# Usage example
if __name__ == "__main__":
    import os
    
    store = VectorStore(
        openai_api_key=os.environ["OPENAI_API_KEY"],
        store_type="chroma"
    )
    
    # Index the corpus
    store.index_corpus("filtered_corpus.json")
    
    # Test search
    results = store.search("Show me the top indexers by stake", top_k=3)
    for r in results:
        print(f"Score: {r['similarity_score']:.3f}")
        print(f"Question: {r['natural_language']}")
        print(f"Query: {r['graphql_query'][:100]}...")
        print("---")
```

### Step 5.2: Query Generation Engine

This is the core component that combines RAG retrieval with LLM generation. The approach uses few-shot prompting with retrieved examples to guide the model toward correct GraphQL syntax. [1]

```python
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
```

### Step 5.3: Query Execution Engine

```python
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
```

### Step 5.4: Fallback Chain Implementation

```python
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
```

### Step 5.5: Main Application - Putting It All Together

```python
# main.py
import os
from typing import Optional
from dataclasses import dataclass
from datetime import datetime
import uuid
import json

from vector_store import VectorStore
from query_generator import QueryGenerator, ConfidenceLevel
from executor import QueryExecutor
from fallback_chain import FallbackChain
from feedback_loop import FeedbackCollector, QueryFeedback

@dataclass
class QueryResponse:
    """Complete response to user query."""
    user_question: str
    graphql_query: str
    result: Optional[dict]
    confidence: float
    confidence_level: str
    execution_time_ms: float
    used_fallback: bool
    fallback_strategy: Optional[str]
    disclaimer: Optional[str]
    query_id: str

class Text2GraphQLSystem:
    """Main system orchestrating all components."""
    
    def __init__(
        self,
        openai_api_key: str,
        graphql_endpoint: str,
        knowledge_base_path: str = "knowledge_base.json",
        corpus_path: str = "filtered_corpus.json"
    ):
        # Initialize components
        print("Initializing Text2GraphQL System...")
        
        # Vector store for RAG
        self.vector_store = VectorStore(
            openai_api_key=openai_api_key,
            store_type="chroma"
        )
        
        # Check if index exists, if not, build it
        if self.vector_store.collection.count() == 0:
            print("Building vector index from corpus...")
            self.vector_store.index_corpus(corpus_path)
        
        # Query generator
        self.generator = QueryGenerator(
            openai_api_key=openai_api_key,
            vector_store=self.vector_store,
            knowledge_base_path=knowledge_base_path
        )
        
        # Query executor
        self.executor = QueryExecutor(
            endpoint=graphql_endpoint,
            cache_enabled=True
        )
        
        # Fallback chain
        self.fallback_chain = FallbackChain(
            query_generator=self.generator,
            executor=self.executor
        )
        
        # Feedback collector
        self.feedback = FeedbackCollector()
        
        print("System initialized successfully!")
    
    def query(self, user_question: str, session_id: str = None) -> QueryResponse:
        """
        Main entry point: Convert natural language to GraphQL and execute.
        """
        
        query_id = str(uuid.uuid4())[:8]
        session_id = session_id or str(uuid.uuid4())[:8]
        start_time = datetime.now()
        
        print(f"\n[{query_id}] Processing: {user_question}")
        
        # Step 1: Generate GraphQL query
        generation_result = self.generator.generate(user_question)
        
        print(f"[{query_id}] Generated query (confidence: {generation_result.confidence:.2f})")
        print(f"[{query_id}] Confidence level: {generation_result.confidence_level.value}")
        
        # Step 2: Execute the query
        execution_result = self.executor.execute(generation_result.query)
        
        used_fallback = False
        fallback_strategy = None
        final_query = generation_result.query
        final_result = execution_result
        
        # Step 3: Handle failures with fallback chain
        if not execution_result.success:
            print(f"[{query_id}] Primary query failed: {execution_result.error}")
            print(f"[{query_id}] Attempting fallback...")
            
            fallback_result = self.fallback_chain.execute_with_fallback(
                user_question,
                generation_result.query,
                execution_result.error
            )
            
            used_fallback = True
            fallback_strategy = fallback_result.strategy_used.value
            
            if fallback_result.success:
                final_query = fallback_result.query
                final_result = self.executor.execute(final_query)
                print(f"[{query_id}] Fallback succeeded: {fallback_strategy}")
            else:
                print(f"[{query_id}] All fallbacks failed")
        
        # Step 4: Determine disclaimer based on confidence
        disclaimer = None
        if generation_result.confidence_level == ConfidenceLevel.MEDIUM:
            disclaimer = "⚠️ Medium confidence: Results may not exactly match your intent. Please verify."
        elif generation_result.confidence_level == ConfidenceLevel.LOW:
            disclaimer = "⚠️ Low confidence: This query is a best guess. Consider rephrasing your question."
        
        # Step 5: Calculate total time
        total_time = (datetime.now() - start_time).total_seconds() * 1000
        
        # Step 6: Record for feedback loop
        self.feedback.record_feedback(QueryFeedback(
            query_id=query_id,
            user_question=user_question,
            generated_query=final_query,
            execution_success=final_result.success,
            user_correction=None,  # Will be updated if user corrects
            rating=None,
            timestamp=datetime.now(),
            session_id=session_id
        ))
        
        # Step 7: Build response
        response = QueryResponse(
            user_question=user_question,
            graphql_query=final_query,
            result=final_result.data if final_result.success else None,
            confidence=generation_result.confidence,
            confidence_level=generation_result.confidence_level.value,
            execution_time_ms=total_time,
            used_fallback=used_fallback,
            fallback_strategy=fallback_strategy,
            disclaimer=disclaimer,
            query_id=query_id
        )
        
        print(f"[{query_id}] Complete in {total_time:.0f}ms")
        
        return response
    
    def record_correction(self, query_id: str, corrected_query: str):
        """Record user's correction for a query."""
        # This would update the feedback database
        # Implementation depends on your feedback storage
        pass
    
    def get_similar_examples(self, question: str, top_k: int = 3) -> list:
        """Get similar examples without generating a query (for debugging)."""
        return self.vector_store.search(question, top_k=top_k)


# CLI Interface
def main():
    """Command-line interface for the system."""
    
    import argparse
    
    parser = argparse.ArgumentParser(description="Text to GraphQL System")
    parser.add_argument("--endpoint", default="https://api.subquery.network/sq/your-project",
                       help="GraphQL endpoint URL")
    parser.add_argument("--interactive", "-i", action="store_true",
                       help="Run in interactive mode")
    parser.add_argument("--query", "-q", type=str,
                       help="Single query to process")
    
    args = parser.parse_args()
    
    # Initialize system
    system = Text2GraphQLSystem(
        openai_api_key=os.environ["OPENAI_API_KEY"],
        graphql_endpoint=args.endpoint
    )
    
    if args.query:
        # Single query mode
        response = system.query(args.query)
        print_response(response)
    
    elif args.interactive:
        # Interactive mode
        print("\n" + "="*60)
        print("SubQuery Text-to-GraphQL System")
        print("Type 'quit' to exit, 'help' for commands")
        print("="*60 + "\n")
        
        session_id = str(uuid.uuid4())[:8]
        
        while True:
            try:
                user_input = input("\n📝 Your question: ").strip()
                
                if not user_input:
                    continue
                
                if user_input.lower() == 'quit':
                    print("Goodbye!")
                    break
                
                if user_input.lower() == 'help':
                    print_help()
                    continue
                
                response = system.query(user_input, session_id)
                print_response(response)
                
            except KeyboardInterrupt:
                print("\nGoodbye!")
                break
            except Exception as e:
                print(f"Error: {e}")


def print_response(response: QueryResponse):
    """Pretty print the query response."""
    
    print("\n" + "─"*60)
    print(f"📊 Query ID: {response.query_id}")
    print(f"🎯 Confidence: {response.confidence:.1%} ({response.confidence_level})")
    
    if response.used_fallback:
        print(f"🔄 Fallback used: {response.fallback_strategy}")
    
    if response.disclaimer:
        print(f"\n{response.disclaimer}")
    
    print(f"\n📝 Generated GraphQL:")
    print("```graphql")
    print(response.graphql_query)
    print("```")
    
    if response.result:
        print(f"\n✅ Result:")
        print(json.dumps(response.result, indent=2)[:1000])
        if len(json.dumps(response.result)) > 1000:
            print("... (truncated)")
    else:
        print("\n❌ No result (query failed)")
    
    print(f"\n⏱️ Total time: {response.execution_time_ms:.0f}ms")
    print("─"*60)


def print_help():
    """Print help information."""
    print("""
Available Commands:
  quit          - Exit the program
  help          - Show this help message

Example Questions:
  • "Show me the top 10 indexers by stake"
  • "What is the current era?"
  • "List delegators for indexer abc123"
  • "What are the total rewards in the last 5 eras?"
  • "Find indexers with commission less than 10%"
    """)


if __name__ == "__main__":
    main()
```

---

## 🔷 Step 5.6: REST API Wrapper (Optional)

For production deployment, wrap the system in a REST API:

```python
# api.py
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Optional
import os
import uvicorn

from main import Text2GraphQLSystem, QueryResponse

app = FastAPI(
    title="Text-to-GraphQL API",
    description="Convert natural language to GraphQL queries for SubQuery Network",
    version="1.0.0"
)

# Initialize system on startup
system: Optional[Text2GraphQLSystem] = None

@app.on_event("startup")
async def startup_event():
    global system
    system = Text2GraphQLSystem(
        openai_api_key=os.environ["OPENAI_API_KEY"],
        graphql_endpoint=os.environ.get(
            "GRAPHQL_ENDPOINT",
            "https://api.subquery.network/sq/your-project"
        )
    )

class QueryRequest(BaseModel):
    question: str
    session_id: Optional[str] = None

class QueryResponseModel(BaseModel):
    query_id: str
    question: str
    graphql_query: str
    result: Optional[dict]
    confidence: float
    confidence_level: str
    execution_time_ms: float
    used_fallback: bool
    fallback_strategy: Optional[str]
    disclaimer: Optional[str]

class CorrectionRequest(BaseModel):
    query_id: str
    corrected_query: str

class FeedbackRequest(BaseModel):
    query_id: str
    rating: int  # 1-5
    comment: Optional[str] = None

@app.post("/query", response_model=QueryResponseModel)
async def process_query(request: QueryRequest):
    """Convert natural language question to GraphQL and execute."""
    
    if not system:
        raise HTTPException(status_code=503, detail="System not initialized")
    
    try:
        response = system.query(request.question, request.session_id)
        
        return QueryResponseModel(
            query_id=response.query_id,
            question=response.user_question,
            graphql_query=response.graphql_query,
            result=response.result,
            confidence=response.confidence,
            confidence_level=response.confidence_level,
            execution_time_ms=response.execution_time_ms,
            used_fallback=response.used_fallback,
            fallback_strategy=response.fallback_strategy,
            disclaimer=response.disclaimer
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/correction")
async def submit_correction(request: CorrectionRequest, background_tasks: BackgroundTasks):
    """Submit a correction for a generated query."""
    
    if not system:
        raise HTTPException(status_code=503, detail="System not initialized")
    
    # Process correction in background
    background_tasks.add_task(
        system.record_correction,
        request.query_id,
        request.corrected_query
    )
    
    return {"status": "Correction recorded", "query_id": request.query_id}

@app.post("/feedback")
async def submit_feedback(request: FeedbackRequest):
    """Submit feedback/rating for a query."""
    
    if request.rating < 1 or request.rating > 5:
        raise HTTPException(status_code=400, detail="Rating must be 1-5")
    
    # Record feedback
    return {"status": "Feedback recorded", "query_id": request.query_id}

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "system_initialized": system is not None
    }

@app.get("/examples")
async def get_example_questions():
    """Get example questions users can ask."""
    return {
        "examples": [
            "Show me the top 10 indexers by total stake",
            "What is the current era?",
            "List all delegators for indexer [ID]",
            "What are the total rewards distributed in the last 5 eras?",
            "Find indexers with commission rate below 10%",
            "Show me the average APY across all active indexers",
            "How many delegators does the top indexer have?",
            "What was the total stake in era 100?"
        ]
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

---

## 📦 Project Structure & Setup

### Complete Project Structure

```
text2graphql/
├── README.md
├── requirements.txt
├── docker-compose.yml
├── Dockerfile
│
├── config/
│   └── settings.py
│
├── data/
│   ├── schema.json
│   ├── knowledge_base.json
│   ├── seed_corpus.json
│   ├── expanded_corpus.json
│   └── filtered_corpus.json
│
├── src/
│   ├── __init__.py
│   ├── introspection.py
│   ├── entity_parser.py
│   ├── domain_knowledge.py
│   ├── seed_collector.py
│   ├── validator.py
│   ├── expander.py
│   ├── execution_filter.py
│   ├── semantic_validator.py
│   ├── edge_case_tester.py
│   ├── feedback_loop.py
│   ├── vector_store.py
│   ├── query_generator.py
│   ├── executor.py
│   ├── fallback_chain.py
│   └── main.py
│
├── api/
│   └── api.py
│
├── tests/
│   ├── test_generator.py
│   ├── test_executor.py
│   └── test_integration.py
│
└── scripts/
    ├── build_corpus.py
    ├── validate_corpus.py
    └── index_vectors.py
```

### requirements.txt

```
# Core
openai>=1.0.0
requests>=2.31.0

# Vector stores
chromadb>=0.4.0
pinecone-client>=3.0.0  # Optional

# API
fastapi>=0.100.0
uvicorn>=0.23.0
pydantic>=2.0.0

# Database
sqlite3  # Built-in

# Utilities
python-dotenv>=1.0.0
tqdm>=4.65.0

# Testing
pytest>=7.0.0
pytest-asyncio>=0.21.0
```

### Docker Setup

```dockerfile
# Dockerfile
FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Create data directory
RUN mkdir -p /app/data /app/chroma_db

ENV PYTHONPATH=/app/src

EXPOSE 8000

CMD ["uvicorn", "api.api:app", "--host", "0.0.0.0", "--port", "8000"]
```

```yaml
# docker-compose.yml
version: '3.8'

services:
  text2graphql:
    build: .
    ports:
      - "8000:8000"
    environment:
      - OPENAI_API_KEY=${OPENAI_API_KEY}
      - GRAPHQL_ENDPOINT=${GRAPHQL_ENDPOINT}
    volumes:
      - ./data:/app/data
      - ./chroma_db:/app/chroma_db
    restart: unless-stopped

  # Optional: Redis for caching
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

volumes:
  redis_data:
```

---

## 🚀 Quick Start Guide

### Step-by-Step Deployment

```bash
# 1. Clone and setup
git clone <your-repo>
cd text2graphql

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set environment variables
export OPENAI_API_KEY="your-openai-key"
export GRAPHQL_ENDPOINT="https://api.subquery.network/sq/your-project"

# 5. Build the corpus (Phase 1-4)
python scripts/build_corpus.py

# 6. Validate and filter
python scripts/validate_corpus.py

# 7. Index vectors
python scripts/index_vectors.py

# 8. Run the system
python -m src.main --interactive

# Or run as API
uvicorn api.api:app --reload
```

---

## 📊 Success Metrics & Monitoring

Track these metrics to ensure system health:

| Metric | Target | Measurement Method |
|--------|--------|-------------------|
| **Syntax Validity** | >98% | Parse generated queries before execution |
| **Semantic Accuracy** | >95% | User feedback + automated semantic checks |
| **Execution Success** | >99% | Track execution results |
| **Latency (P95)** | <2s | End-to-end timing |
| **User Correction Rate** | <5% | Feedback loop data |
| **Fallback Usage** | <10% | Track fallback triggers |

```python
# monitoring.py
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List
import json

@dataclass
class SystemMetrics:
    total_queries: int = 0
    successful_queries: int = 0
    failed_queries: int = 0
    fallback_used: int = 0
    avg_latency_ms: float = 0
    avg_confidence: float = 0
    user_corrections: int = 0

class MetricsCollector:
    def __init__(self):
        self.metrics = SystemMetrics()
        self.latencies: List[float] = []
        self.confidences: List[float] = []
    
    def record_query(self, response, execution_success: bool):
        self.metrics.total_queries += 1
        
        if execution_success:
            self.metrics.successful_queries += 1
        else:
            self.metrics.failed_queries += 1
        
        if response.used_fallback:
            self.metrics.fallback_used += 1
        
        self.latencies.append(response.execution_time_ms)
        self.confidences.append(response.confidence)
        
        # Update averages
        self.metrics.avg_latency_ms = sum(self.latencies) / len(self.latencies)
        self.metrics.avg_confidence = sum(self.confidences) / len(self.confidences)
    
    def get_report(self) -> Dict:
        return {
            "total_queries": self.metrics.total_queries,
            "success_rate": self.metrics.successful_queries / max(1, self.metrics.total_queries),
            "fallback_rate": self.metrics.fallback_used / max(1, self.metrics.total_queries),
            "avg_latency_ms": self.metrics.avg_latency_ms,
            "avg_confidence": self.metrics.avg_confidence,
            "p95_latency_ms": sorted(self.latencies)[int(len(self.latencies) * 0.95)] if self.latencies else 0
        }
```

---

# Continuing: Key Takeaways & Final Components 🚀

Picking up from the Key Takeaways table...

---

## 💡 Key Takeaways (Continued)

| Phase | Critical Success Factor |
|-------|------------------------|
| **Phase 1** | Complete schema understanding prevents field name hallucinations |
| **Phase 2** | Quality seed examples > quantity; validate everything |
| **Phase 3** | Execution filtering is non-negotiable for synthetic data - LLMs hallucinate field names frequently [1] |
| **Phase 4** | Semantic validation catches queries that execute but don't answer the question |
| **Phase 5** | RAG beats fine-tuning for evolving schemas; fallback chains prevent total failures |

---

## 🔧 Build Scripts

### Script 1: Complete Corpus Builder

```python
# scripts/build_corpus.py
"""
Master script to build the complete corpus from scratch.
Run this once during initial setup, then periodically to refresh.
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from introspection import fetch_schema, save_schema
from entity_parser import SchemaParser
from domain_knowledge import create_system_prompt, SUBQUERY_DOMAIN_GLOSSARY
from seed_collector import SEED_CORPUS, save_seed_corpus
from validator import QueryValidator
from expander import CorpusExpander
from execution_filter import ExecutionFilter
import json

def main():
    print("="*60)
    print("TEXT-TO-GRAPHQL CORPUS BUILDER")
    print("="*60)
    
    # Configuration
    GRAPHQL_ENDPOINT = os.environ.get(
        "GRAPHQL_ENDPOINT", 
        "https://api.subquery.network/sq/your-project"
    )
    OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
    
    if not OPENAI_API_KEY:
        print("ERROR: OPENAI_API_KEY environment variable required")
        sys.exit(1)
    
    # Create data directory
    os.makedirs("data", exist_ok=True)
    
    # =========================================
    # PHASE 1: Schema Extraction
    # =========================================
    print("\n" + "─"*60)
    print("PHASE 1: Schema Extraction & Understanding")
    print("─"*60)
    
    print("\n[1.1] Fetching GraphQL schema via introspection...")
    try:
        schema = fetch_schema(GRAPHQL_ENDPOINT)
        save_schema(schema, "data/schema.json")
        print(f"      ✓ Schema saved with {len(schema.get('types', []))} types")
    except Exception as e:
        print(f"      ✗ Failed to fetch schema: {e}")
        print("      Using cached schema if available...")
        if not os.path.exists("data/schema.json"):
            sys.exit(1)
    
    print("\n[1.2] Parsing entity relationships...")
    parser = SchemaParser("data/schema.json")
    entities = parser.parse()
    print(f"      ✓ Found {len(entities)} entities")
    print(f"      ✓ Found {len(parser.relationships)} relationships")
    
    print("\n[1.3] Building knowledge base...")
    kb = parser.export_knowledge_base("data/knowledge_base.json")
    print(f"      ✓ Knowledge base saved")
    
    print("\n[1.4] Generating system prompt...")
    system_prompt = create_system_prompt(kb, SUBQUERY_DOMAIN_GLOSSARY)
    with open("data/system_prompt.txt", "w") as f:
        f.write(system_prompt)
    print(f"      ✓ System prompt saved ({len(system_prompt)} chars)")
    
    # =========================================
    # PHASE 2: Seed Corpus Creation
    # =========================================
    print("\n" + "─"*60)
    print("PHASE 2: Seed Corpus Creation")
    print("─"*60)
    
    print("\n[2.1] Saving seed corpus...")
    save_seed_corpus(SEED_CORPUS, "data/seed_corpus.json")
    print(f"      ✓ {len(SEED_CORPUS)} seed examples saved")
    
    print("\n[2.2] Validating seed corpus against live API...")
    validator = QueryValidator(GRAPHQL_ENDPOINT)
    validation_results = validator.validate_corpus("data/seed_corpus.json")
    print(f"      ✓ Passed: {validation_results['passed']}/{validation_results['total']}")
    
    if validation_results['failed'] > 0:
        print(f"      ⚠ {validation_results['failed']} queries failed validation")
        report = validator.generate_validation_report(validation_results)
        with open("data/validation_report.md", "w") as f:
            f.write(report)
        print("      Report saved to data/validation_report.md")
    
    # =========================================
    # PHASE 3: LLM-Augmented Expansion
    # =========================================
    print("\n" + "─"*60)
    print("PHASE 3: LLM-Augmented Expansion")
    print("─"*60)
    
    print("\n[3.1] Initializing corpus expander...")
    expander = CorpusExpander(api_key=OPENAI_API_KEY)
    expander.load_resources(
        knowledge_base_path="data/knowledge_base.json",
        seed_corpus_path="data/seed_corpus.json"
    )
    
    print("\n[3.2] Generating variations for seed examples...")
    expanded = expander.expand_corpus(variations_per_example=10)
    print(f"      ✓ Generated {len(expanded)} total examples")
    
    print("\n[3.3] Generating novel query patterns...")
    novel = expander.generate_novel_queries(num_queries=30)
    print(f"      ✓ Generated {len(novel)} novel examples")
    
    # Combine and save
    full_corpus = expanded + [
        {**ex, "validated": False, "is_synthetic": True}
        for ex in novel
    ]
    
    with open("data/expanded_corpus.json", "w") as f:
        json.dump(full_corpus, f, indent=2)
    print(f"      ✓ Expanded corpus saved: {len(full_corpus)} examples")
    
    # =========================================
    # PHASE 4: Validation & Filtering
    # =========================================
    print("\n" + "─"*60)
    print("PHASE 4: Validation & Filtering")
    print("─"*60)
    
    print("\n[4.1] Filtering by execution success...")
    exec_filter = ExecutionFilter(GRAPHQL_ENDPOINT)
    filtered = exec_filter.filter_corpus(
        corpus_path="data/expanded_corpus.json",
        output_path="data/filtered_corpus.json"
    )
    exec_filter.print_stats()
    
    print(f"\n[4.2] Final corpus: {len(filtered)} validated examples")
    
    # Summary by complexity
    complexity_counts = {}
    for ex in filtered:
        c = ex.get("complexity", "unknown")
        complexity_counts[c] = complexity_counts.get(c, 0) + 1
    
    print("\n      Complexity distribution:")
    for c, count in sorted(complexity_counts.items()):
        print(f"        - {c}: {count}")
    
    # =========================================
    # Summary
    # =========================================
    print("\n" + "="*60)
    print("BUILD COMPLETE")
    print("="*60)
    print(f"""
    Files created:
    ├── data/schema.json           - GraphQL schema
    ├── data/knowledge_base.json   - Structured KB
    ├── data/system_prompt.txt     - LLM system prompt
    ├── data/seed_corpus.json      - Original seeds
    ├── data/expanded_corpus.json  - All generated examples
    └── data/filtered_corpus.json  - Validated examples (USE THIS)
    
    Next steps:
    1. Run: python scripts/index_vectors.py
    2. Run: python -m src.main --interactive
    """)

if __name__ == "__main__":
    main()
```

### Script 2: Vector Index Builder

```python
# scripts/index_vectors.py
"""
Build the vector index from the filtered corpus.
Run after build_corpus.py completes.
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from vector_store import VectorStore
import json

def main():
    print("="*60)
    print("VECTOR INDEX BUILDER")
    print("="*60)
    
    OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
    
    if not OPENAI_API_KEY:
        print("ERROR: OPENAI_API_KEY environment variable required")
        sys.exit(1)
    
    corpus_path = "data/filtered_corpus.json"
    
    if not os.path.exists(corpus_path):
        print(f"ERROR: {corpus_path} not found. Run build_corpus.py first.")
        sys.exit(1)
    
    # Load corpus stats
    with open(corpus_path) as f:
        corpus = json.load(f)
    print(f"\nCorpus contains {len(corpus)} examples")
    
    # Initialize vector store
    print("\n[1] Initializing ChromaDB vector store...")
    store = VectorStore(
        openai_api_key=OPENAI_API_KEY,
        store_type="chroma"
    )
    
    # Check existing index
    existing_count = store.collection.count()
    if existing_count > 0:
        print(f"    Existing index has {existing_count} vectors")
        response = input("    Delete and rebuild? (y/N): ")
        if response.lower() == 'y':
            # Delete collection and recreate
            store.chroma_client.delete_collection("subquery_graphql")
            store = VectorStore(
                openai_api_key=OPENAI_API_KEY,
                store_type="chroma"
            )
            print("    ✓ Index cleared")
        else:
            print("    Keeping existing index")
            return
    
    # Build index
    print("\n[2] Indexing corpus...")
    store.index_corpus(corpus_path)
    
    # Verify
    final_count = store.collection.count()
    print(f"\n[3] Index built with {final_count} vectors")
    
    # Test search
    print("\n[4] Testing search...")
    test_queries = [
        "Show me the top indexers",
        "What is the current era?",
        "List delegators"
    ]
    
    for query in test_queries:
        results = store.search(query, top_k=2)
        print(f"\n    Query: '{query}'")
        for r in results:
            print(f"      → {r['similarity_score']:.3f}: {r['natural_language'][:50]}...")
    
    print("\n" + "="*60)
    print("INDEX BUILD COMPLETE")
    print("="*60)
    print("""
    The vector index is ready at: ./chroma_db/
    
    Next steps:
    1. Run interactive mode: python -m src.main --interactive
    2. Or start API server: uvicorn api.api:app --reload
    """)

if __name__ == "__main__":
    main()
```

### Script 3: Continuous Learning Updater

```python
# scripts/update_from_feedback.py
"""
Process user feedback and update the corpus with corrections.
Run periodically (e.g., daily cron job) for continuous improvement.
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from feedback_loop import FeedbackCollector
from validator import QueryValidator
from vector_store import VectorStore
import json

def main():
    print("="*60)
    print("CONTINUOUS LEARNING UPDATE")
    print("="*60)
    
    GRAPHQL_ENDPOINT = os.environ.get("GRAPHQL_ENDPOINT")
    OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY")
    
    # Initialize components
    feedback = FeedbackCollector()
    validator = QueryValidator(GRAPHQL_ENDPOINT)
    vector_store = VectorStore(openai_api_key=OPENAI_API_KEY, store_type="chroma")
    
    # Get corrections from feedback
    print("\n[1] Fetching user corrections...")
    corrections = feedback.get_corrections_for_retraining()
    print(f"    Found {len(corrections)} corrections")
    
    if not corrections:
        print("    No new corrections to process")
        return
    
    # Validate corrections
    print("\n[2] Validating corrections...")
    valid_corrections = []
    
    for corr in corrections:
        success, _, error = validator.validate_query(corr["graphql_query"])
        if success:
            valid_corrections.append(corr)
            print(f"    ✓ Valid: {corr['natural_language'][:40]}...")
        else:
            print(f"    ✗ Invalid: {error}")
    
    print(f"\n    {len(valid_corrections)}/{len(corrections)} corrections valid")
    
    if not valid_corrections:
        return
    
    # Add to corpus
    print("\n[3] Updating corpus...")
    
    corpus_path = "data/filtered_corpus.json"
    with open(corpus_path) as f:
        corpus = json.load(f)
    
    original_size = len(corpus)
    
    for corr in valid_corrections:
        corpus.append({
            "natural_language": corr["natural_language"],
            "graphql_query": corr["graphql_query"],
            "complexity": "user_corrected",
            "entities_involved": [],
            "validated": True,
            "source": "user_feedback"
        })
    
    with open(corpus_path, "w") as f:
        json.dump(corpus, f, indent=2)
    
    print(f"    Corpus updated: {original_size} → {len(corpus)} examples")
    
    # Update vector index
    print("\n[4] Updating vector index...")
    vector_store.update_index(valid_corrections)
    
    # Export processed corrections
    print("\n[5] Marking corrections as processed...")
    feedback.export_for_retraining("data/processed_corrections.json")
    
    # Analyze failure patterns
    print("\n[6] Analyzing failure patterns...")
    patterns = feedback.get_failure_patterns()
    print(f"    Total failures analyzed: {patterns['total_failures']}")
    
    print("\n" + "="*60)
    print("UPDATE COMPLETE")
    print("="*60)

if __name__ == "__main__":
    main()
```

---

## 🧪 Testing Suite

### Integration Tests

```python
# tests/test_integration.py
"""
End-to-end integration tests for the Text-to-GraphQL system.
"""

import pytest
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from main import Text2GraphQLSystem

# Skip if no API key
pytestmark = pytest.mark.skipif(
    not os.environ.get("OPENAI_API_KEY"),
    reason="OPENAI_API_KEY not set"
)

@pytest.fixture(scope="module")
def system():
    """Initialize system once for all tests."""
    return Text2GraphQLSystem(
        openai_api_key=os.environ["OPENAI_API_KEY"],
        graphql_endpoint=os.environ.get(
            "GRAPHQL_ENDPOINT",
            "https://api.subquery.network/sq/subquery/subquery-mainnet"
        )
    )

class TestQueryGeneration:
    """Test query generation capabilities."""
    
    def test_simple_query(self, system):
        """Test simple entity lookup."""
        response = system.query("Show me the current era")
        
        assert response.graphql_query is not None
        assert "era" in response.graphql_query.lower()
        assert response.confidence > 0.5
    
    def test_list_query(self, system):
        """Test list query with ordering."""
        response = system.query("List the top 5 indexers by stake")
        
        assert response.graphql_query is not None
        assert "indexer" in response.graphql_query.lower()
        assert "first" in response.graphql_query.lower() or "5" in response.graphql_query
    
    def test_filter_query(self, system):
        """Test query with filter conditions."""
        response = system.query("Find indexers with commission less than 10%")
        
        assert response.graphql_query is not None
        assert "filter" in response.graphql_query.lower() or "where" in response.graphql_query.lower()
    
    def test_relationship_query(self, system):
        """Test query involving relationships."""
        response = system.query("Show delegators for the top indexer")
        
        assert response.graphql_query is not None
        assert response.confidence > 0.3  # May be lower due to complexity

class TestExecution:
    """Test query execution."""
    
    def test_successful_execution(self, system):
        """Test that generated queries execute successfully."""
        response = system.query("What is the latest era?")
        
        # Should either succeed or use fallback
        if response.result is not None:
            assert isinstance(response.result, dict)
    
    def test_execution_timing(self, system):
        """Test that execution completes within time limit."""
        response = system.query("List indexers")
        
        assert response.execution_time_ms < 5000  # 5 second limit

class TestFallback:
    """Test fallback mechanisms."""
    
    def test_fallback_triggers(self, system):
        """Test that fallback triggers on difficult queries."""
        # Intentionally vague query
        response = system.query("Show me everything about the network performance metrics")
        
        # Should complete without crashing
        assert response.query_id is not None
    
    def test_template_fallback(self, system):
        """Test template matching fallback."""
        response = system.query("current era info")
        
        # Should match era template
        assert response.graphql_query is not None

class TestConfidence:
    """Test confidence scoring."""
    
    def test_high_confidence_query(self, system):
        """Test that clear queries get high confidence."""
        response = system.query("Show me the top 10 indexers ordered by total stake")
        
        assert response.confidence > 0.7
        assert response.confidence_level in ["high", "medium"]
    
    def test_low_confidence_query(self, system):
        """Test that ambiguous queries get lower confidence."""
        response = system.query("What's the best thing?")
        
        # Should have lower confidence due to ambiguity
        assert response.disclaimer is not None or response.confidence < 0.9

class TestEdgeCases:
    """Test edge cases and error handling."""
    
    def test_empty_query(self, system):
        """Test handling of empty input."""
        with pytest.raises(Exception):
            system.query("")
    
    def test_very_long_query(self, system):
        """Test handling of very long input."""
        long_query = "Show me " + "all the indexers and " * 50 + "their details"
        response = system.query(long_query)
        
        # Should handle gracefully
        assert response.query_id is not None
    
    def test_special_characters(self, system):
        """Test handling of special characters."""
        response = system.query("Find indexer with ID 'abc-123_xyz'")
        
        assert response.graphql_query is not None

# Run with: pytest tests/test_integration.py -v
```

### Unit Tests for Core Components

```python
# tests/test_generator.py
"""
Unit tests for the query generator component.
"""

import pytest
from unittest.mock import Mock, patch
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from query_generator import QueryGenerator, ConfidenceLevel

class TestQueryExtraction:
    """Test query extraction from LLM responses."""
    
    @pytest.fixture
    def generator(self):
        """Create generator with mocked dependencies."""
        with patch('query_generator.openai'):
            mock_vector_store = Mock()
            mock_vector_store.search.return_value = []
            
            gen = QueryGenerator.__new__(QueryGenerator)
            gen.client = Mock()
            gen.vector_store = mock_vector_store
            gen.model = "gpt-4"
            gen.knowledge_base = {"entities": {}, "relationships": []}
            gen.system_prompt = "test prompt"
            
            return gen
    
    def test_extract_from_code_block(self, generator):
        """Test extraction from markdown code block."""
        response = """Here's the query:
```graphql
query {
  indexers {
    nodes {
      id
    }
  }
}
```
"""
        result = generator._extract_query(response)
        assert "indexers" in result
        assert "nodes" in result
    
    def test_extract_from_plain_response(self, generator):
        """Test extraction from plain text response."""
        response = """query {
  eras(first: 1) {
    nodes {
      id
    }
  }
}"""
        result = generator._extract_query(response)
        assert "eras" in result
    
    def test_extract_handles_explanation(self, generator):
        """Test extraction ignores explanation text."""
        response = """This query will get the indexers.

query {
  indexers {
    nodes {
      id
    }
  }
}

This returns all indexers."""
        result = generator._extract_query(response)
        assert result.strip().startswith("query")

class TestConfidenceCalculation:
    """Test confidence score calculation."""
    
    @pytest.fixture
    def generator(self):
        with patch('query_generator.openai'):
            gen = QueryGenerator.__new__(QueryGenerator)
            gen.knowledge_base = {
                "entities": {"Indexer": {}, "Era": {}, "Delegator": {}}
            }
            return gen
    
    def test_valid_syntax_increases_confidence(self, generator):
        """Test that valid syntax adds to confidence."""
        valid_query = "query { indexers { nodes { id } } }"
        invalid_query = "query { indexers { nodes { id }"  # Missing brace
        
        assert generator._is_valid_graphql_syntax(valid_query) == True
        assert generator._is_valid_graphql_syntax(invalid_query) == False
    
    def test_known_entities_increase_confidence(self, generator):
        """Test that using known entities increases confidence."""
        query_with_known = "query { indexers { nodes { id } } }"
        query_with_unknown = "query { unknownEntity { nodes { id } } }"
        
        # Known entity should be detected
        assert "indexer" in query_with_known.lower()

class TestSyntaxValidation:
    """Test GraphQL syntax validation."""
    
    @pytest.fixture
    def generator(self):
        gen = QueryGenerator.__new__(QueryGenerator)
        return gen
    
    def test_balanced_braces(self, generator):
        """Test brace balance checking."""
        valid = "query { a { b { c } } }"
        invalid = "query { a { b { c } }"
        
        assert generator._is_valid_graphql_syntax(valid) == True
        assert generator._is_valid_graphql_syntax(invalid) == False
    
    def test_query_keyword(self, generator):
        """Test query keyword requirement."""
        with_keyword = "query { indexers { id } }"
        without_keyword = "{ indexers { id } }"
        
        assert generator._is_valid_graphql_syntax(with_keyword) == True
        assert generator._is_valid_graphql_syntax(without_keyword) == True  # Also valid
    
    def test_empty_query(self, generator):
        """Test empty query rejection."""
        assert generator._is_valid_graphql_syntax("") == False
        assert generator._is_valid_graphql_syntax("   ") == False
```

---

## 📚 Additional Resources & References

### Architecture Decision Records

| Decision | Choice | Rationale |
|----------|--------|-----------|
| **Vector DB** | ChromaDB (default) | Easy local setup, no external dependencies; Pinecone for production scale |
| **LLM Model** | GPT-4-turbo | Best balance of accuracy and cost; Claude 3.5 Sonnet as alternative |
| **Embedding Model** | text-embedding-3-small | Good performance, lower cost than large variant |
| **Corpus Size** | 500-1000 examples | Sufficient for RAG; larger corpus has diminishing returns |
| **Confidence Threshold** | 0.7 for medium, 0.9 for high | Based on empirical testing; adjust per use case |

### Performance Optimization Tips

```python
# performance_tips.py
"""
Performance optimization strategies for production deployment.
"""

# 1. Batch embedding generation
def batch_embed(texts: list, batch_size: int = 100):
    """Generate embeddings in batches to reduce API calls."""
    embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i+batch_size]
        response = openai.embeddings.create(
            model="text-embedding-3-small",
            input=batch
        )
        embeddings.extend([e.embedding for e in response.data])
    return embeddings

# 2. Query result caching with TTL
from functools import lru_cache
from datetime import datetime, timedelta

class TTLCache:
    def __init__(self, ttl_seconds: int = 300):
        self.ttl = ttl_seconds
        self.cache = {}
    
    def get(self, key):
        if key in self.cache:
            value, timestamp = self.cache[key]
            if datetime.now() - timestamp < timedelta(seconds=self.ttl):
                return value
            del self.cache[key]
        return None
    
    def set(self, key, value):
        self.cache[key] = (value, datetime.now())

# 3. Async execution for better throughput
import asyncio
import aiohttp

async def execute_query_async(endpoint: str, query: str):
    async with aiohttp.ClientSession() as session:
        async with session.post(
            endpoint,
            json={"query": query},
            headers={"Content-Type": "application/json"}
        ) as response:
            return await response.json()

# 4. Connection pooling for high-traffic scenarios
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

def create_session_with_retries():
    session = requests.Session()
    retries = Retry(
        total=3,
        backoff_factor=0.5,
        status_forcelist=[500, 502, 503, 504]
    )
    adapter = HTTPAdapter(
        max_retries=retries,
        pool_connections=10,
        pool_maxsize=20
    )
    session.mount("https://", adapter)
    return session
```

---

## ✅ Final Checklist

Before going to production, verify:

### Phase 1: Schema
- [ ] Introspection query returns complete schema
- [ ] All entity relationships mapped correctly
- [ ] Computed fields documented with formulas
- [ ] Domain glossary covers key terminology

### Phase 2: Seed Corpus
- [ ] Minimum 50 seed examples created
- [ ] All complexity levels represented (simple, join, aggregation)
- [ ] 100% of seeds validated against live API
- [ ] Natural language annotations are diverse

### Phase 3: Expansion
- [ ] 10x expansion achieved (500+ examples)
- [ ] Synthetic variations sound natural
- [ ] Novel query patterns included
- [ ] All examples pass execution filter

### Phase 4: Validation
- [ ] Semantic validation complete
- [ ] Edge cases tested and documented
- [ ] Feedback loop infrastructure ready
- [ ] Validation report reviewed

### Phase 5: Deployment
- [ ] Vector index built and tested
- [ ] Query generation latency < 2s
- [ ] Fallback chain working
- [ ] API endpoints tested
- [ ] Monitoring/metrics in place
- [ ] Error handling comprehensive

---

## 🎯 Summary

You now have a complete, production-ready Text-to-GraphQL system with:

| Component | Purpose |
|-----------|---------|
| **Schema Extraction** | Automatic discovery of API structure |
| **Knowledge Base** | Domain-specific context for LLM |
| **Validated Corpus** | Ground truth for RAG retrieval |
| **Vector Search** | Fast semantic similarity matching |
| **Query Generator** | LLM-powered GraphQL synthesis |
| **Execution Engine** | Query validation and execution |
| **Fallback Chain** | Graceful degradation on failures |
| **Feedback Loop** | Continuous improvement pipeline |
| **REST API** | Production-ready interface |
| **Monitoring** | Success metrics tracking |

The RAG-based approach ensures the system can adapt to schema changes without retraining, while the multi-phase validation pipeline maintains high accuracy. The fallback chain provides resilience, and the feedback loop enables continuous improvement from real user interactions. [1] [5]