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