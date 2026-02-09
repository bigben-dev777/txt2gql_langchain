# scripts/index_vectors.py
"""
Build the vector index from the filtered corpus.
Run after build_corpus.py completes.
"""

import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from src.vector_store import VectorStore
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