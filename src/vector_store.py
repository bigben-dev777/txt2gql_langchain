# vector_store.py
import openai
from typing import List, Dict, Tuple
import json
import numpy as np

# Option 1: Using Pinecone
try:
    from pinecone import Pinecone, ServerlessSpec
    PINECONE_AVAILABLE = True
except ImportError:
    PINECONE_AVAILABLE = False

# Option 2: Using ChromaDB (local, easier setup)
try:
    import chromadb
    from chromadb.utils import embedding_functions
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False

class VectorStore:
    """Vector store for semantic search over query corpus."""
    
    def __init__(
        self, 
        openai_api_key: str,
        store_type: str = "chroma",  # "chroma" or "pinecone"
        pinecone_api_key: str = None
    ):
        self.openai_client = openai.OpenAI(api_key=openai_api_key)
        self.store_type = store_type
        self.embedding_model = "text-embedding-3-small"
        
        if store_type == "pinecone" and PINECONE_AVAILABLE:
            self.pc = Pinecone(api_key=pinecone_api_key)
            self._init_pinecone()
        elif store_type == "chroma" and CHROMA_AVAILABLE:
            self._init_chroma()
        else:
            raise ValueError(f"Store type {store_type} not available")
    
    def _init_pinecone(self):
        """Initialize Pinecone index."""
        index_name = "subquery-graphql"
        
        # Create index if not exists
        if index_name not in self.pc.list_indexes().names():
            self.pc.create_index(
                name=index_name,
                dimension=1536,  # text-embedding-3-small dimension
                metric="cosine",
                spec=ServerlessSpec(cloud="aws", region="us-east-1")
            )
        
        self.index = self.pc.Index(index_name)
    
    def _init_chroma(self):
        """Initialize ChromaDB collection."""
        self.chroma_client = chromadb.PersistentClient(path="./chroma_db")
        
        # Use OpenAI embeddings
        openai_ef = embedding_functions.OpenAIEmbeddingFunction(
            api_key=self.openai_client.api_key,
            model_name=self.embedding_model
        )
        
        self.collection = self.chroma_client.get_or_create_collection(
            name="subquery_graphql",
            embedding_function=openai_ef,
            metadata={"hnsw:space": "cosine"}
        )
    
    def _get_embedding(self, text: str) -> List[float]:
        """Get embedding for text using OpenAI."""
        response = self.openai_client.embeddings.create(
            model=self.embedding_model,
            input=text
        )
        return response.data[0].embedding
    
    def index_corpus(self, corpus_path: str = "filtered_corpus.json"):
        """Index entire corpus into vector store."""
        
        with open(corpus_path) as f:
            corpus = json.load(f)
        
        print(f"Indexing {len(corpus)} examples...")
        
        if self.store_type == "chroma":
            # ChromaDB batch indexing
            ids = []
            documents = []
            metadatas = []
            
            for i, example in enumerate(corpus):
                ids.append(f"query_{i}")
                documents.append(example["natural_language"])
                metadatas.append({
                    "graphql_query": example["graphql_query"],
                    "complexity": example.get("complexity", "unknown"),
                    "entities": json.dumps(example.get("entities_involved", []))
                })
            
            # Batch upsert
            batch_size = 100
            for i in range(0, len(ids), batch_size):
                self.collection.upsert(
                    ids=ids[i:i+batch_size],
                    documents=documents[i:i+batch_size],
                    metadatas=metadatas[i:i+batch_size]
                )
                print(f"  Indexed {min(i+batch_size, len(ids))}/{len(ids)}")
        
        elif self.store_type == "pinecone":
            # Pinecone batch indexing
            vectors = []
            
            for i, example in enumerate(corpus):
                embedding = self._get_embedding(example["natural_language"])
                vectors.append({
                    "id": f"query_{i}",
                    "values": embedding,
                    "metadata": {
                        "natural_language": example["natural_language"],
                        "graphql_query": example["graphql_query"],
                        "complexity": example.get("complexity", "unknown")
                    }
                })
                
                # Batch upsert every 100 vectors
                if len(vectors) >= 100:
                    self.index.upsert(vectors=vectors)
                    vectors = []
                    print(f"  Indexed {i+1}/{len(corpus)}")
            
            # Final batch
            if vectors:
                self.index.upsert(vectors=vectors)
        
        print("Indexing complete!")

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