# expander.py
import openai
import json
from typing import List, Dict
import random

class CorpusExpander:
    def __init__(self, api_key: str, model: str = "gpt-4-turbo"):
        self.client = openai.OpenAI(api_key=api_key)
        self.model = model
        
    def load_resources(
        self, 
        knowledge_base_path: str = "knowledge_base.json",
        seed_corpus_path: str = "seed_corpus.json"
    ):
        """Load schema knowledge and seed examples."""
        with open(knowledge_base_path) as f:
            self.knowledge_base = json.load(f)
        
        with open(seed_corpus_path) as f:
            self.seed_corpus = json.load(f)
            # Only use validated examples
            self.seed_corpus = [ex for ex in self.seed_corpus if ex.get("validated", False)]
    
    def _create_expansion_prompt(self, seed_example: dict, num_variations: int = 5) -> str:
        """Create prompt for generating variations."""
        
        # Select diverse examples for few-shot context
        other_examples = [ex for ex in self.seed_corpus if ex != seed_example]
        few_shot_examples = random.sample(other_examples, min(3, len(other_examples)))
        
        few_shot_text = "\n\n".join([
            f"Question: {ex['natural_language']}\nGraphQL:\n```graphql\n{ex['graphql_query']}\n```"
            for ex in few_shot_examples
        ])
        
        return f"""You are a data annotation expert creating training data for a Text-to-GraphQL system.

## Schema Context
Available entities: {', '.join(list(self.knowledge_base['entities'].keys())[:10])}

## Few-Shot Examples
{few_shot_text}

## Task
Given this seed example:
- Question: "{seed_example['natural_language']}"
- GraphQL Query:
{seed_example['graphql_query']}

Generate {num_variations} semantically equivalent but linguistically diverse natural language questions that would produce the SAME GraphQL query.

Requirements:
1. Each variation should sound natural and different
2. Use synonyms, different phrasings, formal/informal tones
3. Some can be more specific, some more general
4. Include variations a non-technical user might ask
5. Keep the semantic meaning identical

Output as JSON array:
["variation 1", "variation 2", ...]"""

    def expand_single_example(self, seed_example: dict, num_variations: int = 10) -> List[str]:
        """Generate variations for a single seed example."""
        
        prompt = self._create_expansion_prompt(seed_example, num_variations)
        
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You generate diverse natural language variations for GraphQL training data."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.8,  # Higher temperature for diversity
            max_tokens=1000
        )
        
        try:
            variations = json.loads(response.choices[0].message.content)
            return variations
        except json.JSONDecodeError:
            # Try to extract from markdown code block
            content = response.choices[0].message.content
            if "```json" in content:
                json_str = content.split("```json")[1].split("```")[0]
                return json.loads(json_str)
            return []
    
    def expand_corpus(self, variations_per_example: int = 10) -> List[dict]:
        """Expand entire corpus with variations."""
        expanded_corpus = []
        
        for i, seed in enumerate(self.seed_corpus):
            print(f"Expanding {i+1}/{len(self.seed_corpus)}: {seed['natural_language'][:40]}...")
            
            # Add original
            expanded_corpus.append(seed)
            
            # Generate variations
            variations = self.expand_single_example(seed, variations_per_example)
            
            for var in variations:
                expanded_corpus.append({
                    "natural_language": var,
                    "graphql_query": seed["graphql_query"],
                    "complexity": seed["complexity"],
                    "entities_involved": seed["entities_involved"],
                    "description": f"Variation of: {seed['description']}",
                    "validated": False,  # Needs re-validation
                    "is_synthetic": True,
                    "source_seed_index": i
                })
        
        return expanded_corpus
    
    def generate_novel_queries(self, num_queries: int = 20) -> List[dict]:
        """Generate entirely new query patterns not in seed corpus."""
        
        entities_list = list(self.knowledge_base["entities"].keys())[:10]
        relationships = self.knowledge_base.get("relationships", [])[:10]
        
        prompt = f"""You are creating training data for a SubQuery Network Text-to-GraphQL system.

## Available Entities
{json.dumps(entities_list, indent=2)}

## Relationships
{json.dumps(relationships, indent=2)}

## Existing Query Patterns (avoid duplicating these)
{json.dumps([ex['natural_language'] for ex in self.seed_corpus[:5]], indent=2)}

## Task
Generate {num_queries} NEW and DIVERSE (question, GraphQL query) pairs that:
1. Cover different query patterns (filters, aggregations, nested queries, pagination)
2. Are realistic questions a user would ask about blockchain indexing data
3. Use correct GraphQL syntax for the SubQuery schema
4. Range from simple to complex

Output as JSON array of objects:
[
  {{
    "natural_language": "question here",
    "graphql_query": "query {{ ... }}",
    "complexity": "simple|single_join|multi_join|aggregation",
    "entities_involved": ["Entity1", "Entity2"]
  }}
]"""

        response = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": "You are a GraphQL expert creating training data."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=4000
        )
        
        try:
            content = response.choices[0].message.content
            if "```json" in content:
                json_str = content.split("```json")[1].split("```")[0]
                return json.loads(json_str)
            return json.loads(content)
        except:
            return []

# Usage
if __name__ == "__main__":
    import os
    
    expander = CorpusExpander(api_key=os.environ["OPENAI_API_KEY"])
    expander.load_resources()
    
    # Expand existing examples
    expanded = expander.expand_corpus(variations_per_example=10)
    
    # Generate novel queries
    novel = expander.generate_novel_queries(num_queries=30)
    
    # Combine and save
    full_corpus = expanded + novel
    
    with open("expanded_corpus.json", "w") as f:
        json.dump(full_corpus, f, indent=2)
    
    print(f"Expanded corpus: {len(full_corpus)} total examples")