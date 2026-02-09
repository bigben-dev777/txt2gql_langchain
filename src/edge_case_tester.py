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