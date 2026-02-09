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