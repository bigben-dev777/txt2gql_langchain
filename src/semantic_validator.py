# semantic_validator.py
import openai
import json
from typing import List, Tuple

class SemanticValidator:
    """Verify that queries actually answer the questions asked."""
    
    def __init__(self, api_key: str):
        self.client = openai.OpenAI(api_key=api_key)
    
    def validate_semantic_match(
        self, 
        question: str, 
        query: str, 
        result: dict
    ) -> Tuple[bool, str, float]:
        """
        Check if query semantically answers the question.
        Returns: (is_valid, explanation, confidence_score)
        """
        
        prompt = f"""Analyze if this GraphQL query correctly answers the user's question.

## User Question
"{question}"

## GraphQL Query

{query}


## Query Result (sample)
{json.dumps(result, indent=2)[:1000]}

## Analysis Required
1. Does the query fetch the right entities?
2. Does it apply correct filters for the question?
3. Does it return the fields needed to answer the question?
4. Are there any semantic mismatches?

Respond in JSON format:
{{
  "is_valid": true/false,
  "confidence": 0.0-1.0,
  "explanation": "brief explanation",
  "issues": ["list of issues if any"]
}}"""

        response = self.client.chat.completions.create(
            model="gpt-4-turbo",
            messages=[
                {"role": "system", "content": "You are a GraphQL query validator."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.1
        )
        
        try:
            result = json.loads(response.choices[0].message.content)
            return (
                result["is_valid"],
                result["explanation"],
                result["confidence"]
            )
        except:
            return (False, "Failed to parse validation response", 0.0)
    
    def validate_corpus(self, corpus_path: str = "filtered_corpus.json") -> dict:
        """Validate semantic correctness of entire corpus."""
        
        with open(corpus_path) as f:
            corpus = json.load(f)
        
        results = {
            "total": len(corpus),
            "semantically_valid": 0,
            "flagged_for_review": [],
            "confidence_distribution": {"high": 0, "medium": 0, "low": 0}
        }
        
        for i, example in enumerate(corpus):
            if i % 20 == 0:
                print(f"Semantic validation {i}/{len(corpus)}...")
            
            # Skip if no execution result
            if not example.get("execution_result"):
                continue
            
            is_valid, explanation, confidence = self.validate_semantic_match(
                example["natural_language"],
                example["graphql_query"],
                example["execution_result"]
            )
            
            example["semantic_validation"] = {
                "is_valid": is_valid,
                "confidence": confidence,
                "explanation": explanation
            }
            
            if is_valid and confidence > 0.8:
                results["semantically_valid"] += 1
                results["confidence_distribution"]["high"] += 1
            elif confidence > 0.5:
                results["confidence_distribution"]["medium"] += 1
                if not is_valid:
                    results["flagged_for_review"].append({
                        "index": i,
                        "question": example["natural_language"],
                        "explanation": explanation
                    })
            else:
                results["confidence_distribution"]["low"] += 1
                results["flagged_for_review"].append({
                    "index": i,
                    "question": example["natural_language"],
                    "explanation": explanation
                })
        
        # Save updated corpus
        with open(corpus_path, "w") as f:
            json.dump(corpus, f, indent=2)
        
        return results