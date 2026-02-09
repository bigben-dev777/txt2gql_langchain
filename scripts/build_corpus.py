# scripts/build_corpus.py
"""
Master script to build the complete corpus from scratch.
Run this once during initial setup, then periodically to refresh.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import json

from dotenv import load_dotenv

from src.domain_knowledge import (
    SUBQUERY_DOMAIN_GLOSSARY,
    create_system_prompt,
)
from src.entity_parser import SchemaParser
from src.execution_filter import ExecutionFilter
from src.expander import CorpusExpander
from src.introspection import fetch_schema, save_schema
from src.seed_collector import SEED_CORPUS, save_seed_corpus
from src.validator import QueryValidator

load_dotenv()


def main():
    print("=" * 60)
    print("TEXT-TO-GRAPHQL CORPUS BUILDER")
    print("=" * 60)

    # Configuration
    GRAPHQL_ENDPOINT = os.environ.get(
        "GRAPHQL_ENDPOINT", "https://api.subquery.network/sq/your-project"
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
    print("\n" + "─" * 60)
    print("PHASE 1: Schema Extraction & Understanding")
    print("─" * 60)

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
    print("\n" + "─" * 60)
    print("PHASE 2: Seed Corpus Creation")
    print("─" * 60)

    print("\n[2.1] Saving seed corpus...")
    save_seed_corpus(SEED_CORPUS, "data/seed_corpus.json")
    print(f"      ✓ {len(SEED_CORPUS)} seed examples saved")

    print("\n[2.2] Validating seed corpus against live API...")
    validator = QueryValidator(GRAPHQL_ENDPOINT)
    validation_results = validator.validate_corpus("data/seed_corpus.json")
    print(
        f"      ✓ Passed: {validation_results['passed']}/{validation_results['total']}"
    )

    if validation_results["failed"] > 0:
        print(f"      ⚠ {validation_results['failed']} queries failed validation")
        report = validator.generate_validation_report(validation_results)
        with open("data/validation_report.md", "w") as f:
            f.write(report)
        print("      Report saved to data/validation_report.md")

    # =========================================
    # PHASE 3: LLM-Augmented Expansion
    # =========================================
    print("\n" + "─" * 60)
    print("PHASE 3: LLM-Augmented Expansion")
    print("─" * 60)

    print("\n[3.1] Initializing corpus expander...")
    expander = CorpusExpander(api_key=OPENAI_API_KEY)
    expander.load_resources(
        knowledge_base_path="data/knowledge_base.json",
        seed_corpus_path="data/seed_corpus.json",
    )

    print("\n[3.2] Generating variations for seed examples...")
    expanded = expander.expand_corpus(variations_per_example=10)
    print(f"      ✓ Generated {len(expanded)} total examples")

    print("\n[3.3] Generating novel query patterns...")
    novel = expander.generate_novel_queries(num_queries=30)
    print(f"      ✓ Generated {len(novel)} novel examples")

    # Combine and save
    full_corpus = expanded + [
        {**ex, "validated": False, "is_synthetic": True} for ex in novel
    ]

    with open("data/expanded_corpus.json", "w") as f:
        json.dump(full_corpus, f, indent=2)
    print(f"      ✓ Expanded corpus saved: {len(full_corpus)} examples")

    # =========================================
    # PHASE 4: Validation & Filtering
    # =========================================
    print("\n" + "─" * 60)
    print("PHASE 4: Validation & Filtering")
    print("─" * 60)

    print("\n[4.1] Filtering by execution success...")
    exec_filter = ExecutionFilter(GRAPHQL_ENDPOINT)
    filtered = exec_filter.filter_corpus(
        corpus_path="data/expanded_corpus.json", output_path="data/filtered_corpus.json"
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
    print("\n" + "=" * 60)
    print("BUILD COMPLETE")
    print("=" * 60)
    print(
        f"""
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
    """
    )


if __name__ == "__main__":
    main()
