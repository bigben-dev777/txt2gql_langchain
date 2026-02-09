# validator.py
import requests
import json
from typing import Tuple, Optional
import time

class QueryValidator:
    def __init__(self, endpoint: str, timeout: int = 30):
        self.endpoint = endpoint
        self.timeout = timeout
        self.validation_results = []
    
    def validate_query(self, query: str) -> Tuple[bool, Optional[dict], Optional[str]]:
        """
        Execute query and return (success, result, error_message).
        """
        try:
            response = requests.post(
                self.endpoint,
                json={"query": query},
                headers={"Content-Type": "application/json"},
                timeout=self.timeout
            )
            
            data = response.json()
            
            # Check for GraphQL errors
            if "errors" in data:
                error_msg = data["errors"][0].get("message", "Unknown GraphQL error")
                return False, None, error_msg
            
            # Check for empty results (might indicate wrong field names)
            if "data" in data:
                return True, data["data"], None
            
            return False, None, "No data in response"
            
        except requests.exceptions.Timeout:
            return False, None, "Query timeout exceeded"
        except requests.exceptions.RequestException as e:
            return False, None, f"Request failed: {str(e)}"
        except json.JSONDecodeError:
            return False, None, "Invalid JSON response"
    
    def validate_corpus(self, corpus_path: str = "seed_corpus.json") -> dict:
        """Validate entire seed corpus."""
        with open(corpus_path) as f:
            corpus = json.load(f)
        
        results = {
            "total": len(corpus),
            "passed": 0,
            "failed": 0,
            "details": []
        }
        
        for i, example in enumerate(corpus):
            print(f"Validating {i+1}/{len(corpus)}: {example['natural_language'][:50]}...")
            
            success, data, error = self.validate_query(example["graphql_query"])
            
            result = {
                "index": i,
                "natural_language": example["natural_language"],
                "success": success,
                "error": error
            }
            
            if success:
                results["passed"] += 1
                example["validated"] = True
                example["execution_result"] = data
            else:
                results["failed"] += 1
                result["query"] = example["graphql_query"]
            
            results["details"].append(result)
            time.sleep(0.5)  # Rate limiting
        
        # Save updated corpus with validation status
        with open(corpus_path, "w") as f:
            json.dump(corpus, f, indent=2)
        
        return results

    def generate_validation_report(self, results: dict) -> str:
        """Generate human-readable validation report."""
        report = f"""
# Seed Corpus Validation Report

## Summary
- **Total Examples**: {results['total']}
- **Passed**: {results['passed']} ({results['passed']/results['total']*100:.1f}%)
- **Failed**: {results['failed']} ({results['failed']/results['total']*100:.1f}%)

## Failed Queries
"""
        for detail in results["details"]:
            if not detail["success"]:
                report += f"""
### Example {detail['index']}
- **Question**: {detail['natural_language']}
- **Error**: {detail['error']}
{detail.get('query', 'N/A')}
"""
        return report

# Usage
if __name__ == "__main__":
    validator = QueryValidator(
        endpoint="https://index-api.onfinality.io/sq/subquery/subquery-mainnet"
    )
    results = validator.validate_corpus()
    report = validator.generate_validation_report(results)
    
    with open("validation_report.md", "w") as f:
        f.write(report)
    
    print(f"\nValidation complete: {results['passed']}/{results['total']} passed")