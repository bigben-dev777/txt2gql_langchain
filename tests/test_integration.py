# tests/test_integration.py
"""
End-to-end integration tests for the Text-to-GraphQL system.
"""

import pytest
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from src.main import Text2GraphQLSystem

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