# introspection.py
import requests
import json

SUBQUERY_ENDPOINT = "https://api.subquery.network/sq/your-project"

INTROSPECTION_QUERY = """
query IntrospectionQuery {
  __schema {
    types {
      name
      kind
      description
      fields {
        name
        description
        type {
          name
          kind
          ofType {
            name
            kind
          }
        }
        args {
          name
          type {
            name
            kind
          }
        }
      }
    }
    queryType {
      name
      fields {
        name
        description
        args {
          name
          description
          type {
            name
            kind
          }
        }
      }
    }
  }
}
"""

def fetch_schema(endpoint: str) -> dict:
    """Fetch complete GraphQL schema via introspection."""
    response = requests.post(
        endpoint,
        json={"query": INTROSPECTION_QUERY},
        headers={"Content-Type": "application/json"}
    )
    response.raise_for_status()
    return response.json()["data"]["__schema"]

def save_schema(schema: dict, filepath: str = "schema.json"):
    """Persist schema for later processing."""
    with open(filepath, "w") as f:
        json.dump(schema, f, indent=2)
    print(f"Schema saved to {filepath}")

if __name__ == "__main__":
    schema = fetch_schema(SUBQUERY_ENDPOINT)
    save_schema(schema)