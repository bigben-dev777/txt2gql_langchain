# execution_filter.py
import json
from src.validator import QueryValidator
from typing import List
import time

class ExecutionFilter:
    """Filter synthetic queries by actual execution success."""
    
    def __init__(self, endpoint: str):
        self.validator = QueryValidator(endpoint)
        self.stats = {
            "total": 0,
            "syntax_valid": 0,
            "execution_success": 0,
            "non_empty_results": 0
        }
    
    def filter_corpus(
        self, 
        corpus_path: str = "expanded_corpus.json",
        output_path: str = "filtered_corpus.json"
    ) -> List[dict]:
        """Filter corpus to only include executable queries."""
        
        with open(corpus_path) as f:
            corpus = json.load(f)
        
        self.stats["total"] = len(corpus)
        filtered = []
        
        for i, example in enumerate(corpus):
            if i % 10 == 0:
                print(f"Filtering {i}/{len(corpus)}...")
            
            # Skip already validated examples
            if example.get("validated"):
                filtered.append(example)
                self.stats["syntax_valid"] += 1
                self.stats["execution_success"] += 1
                self.stats["non_empty_results"] += 1
                continue
            
            success, data, error = self.validator.validate_query(
                example["graphql_query"]
            )
            
            if success:
                self.stats["syntax_valid"] += 1
                self.stats["execution_success"] += 1
                
                # Check for non-empty results
                if self._has_meaningful_data(data):
                    self.stats["non_empty_results"] += 1
                    example["validated"] = True
                    example["execution_result"] = data
                    filtered.append(example)
                else:
                    # Query works but returns empty - might still be valid
                    example["validated"] = True
                    example["returns_empty"] = True
                    filtered.append(example)
            else:
                # Log failed queries for analysis
                print(f"  FAILED: {error}")
            
            time.sleep(0.3)  # Rate limiting
        
        # Save filtered corpus
        with open(output_path, "w") as f:
            json.dump(filtered, f, indent=2)
        
        return filtered
    
    def _has_meaningful_data(self, data: dict) -> bool:
        """Check if query result contains actual data."""
        if not data:
            return False
        
        def check_nested(obj):
            if isinstance(obj, dict):
                if "nodes" in obj and obj["nodes"]:
                    return True
                if "edges" in obj and obj["edges"]:
                    return True
                return any(check_nested(v) for v in obj.values())
            if isinstance(obj, list):
                return len(obj) > 0
            return obj is not None
        
        return check_nested(data)
    
    def print_stats(self):
        """Print filtering statistics."""
        print(f"""
Execution Filtering Results
===========================
Total examples:      {self.stats['total']}
Syntax valid:        {self.stats['syntax_valid']} ({self.stats['syntax_valid']/self.stats['total']*100:.1f}%)
Execution success:   {self.stats['execution_success']} ({self.stats['execution_success']/self.stats['total']*100:.1f}%)
Non-empty results:   {self.stats['non_empty_results']} ({self.stats['non_empty_results']/self.stats['total']*100:.1f}%)
""")

# Usage
if __name__ == "__main__":
    filter = ExecutionFilter(
        endpoint="https://api.subquery.network/sq/your-testnet-project"
    )
    filtered = filter.filter_corpus()
    filter.print_stats()