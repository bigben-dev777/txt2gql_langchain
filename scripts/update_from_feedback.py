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
