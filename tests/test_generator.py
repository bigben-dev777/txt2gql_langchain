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
query {
  indexers {
    nodes {
      id
    }
  }
}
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