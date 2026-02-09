# main.py
import os
from typing import Optional
from dataclasses import dataclass
from datetime import datetime
import uuid
import json

from src.vector_store import VectorStore
from src.query_generator import QueryGenerator, ConfidenceLevel
from src.executor import QueryExecutor
from src.fallback_chain import FallbackChain
from src.feedback_loop import FeedbackCollector, QueryFeedback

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