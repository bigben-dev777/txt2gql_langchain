# entity_parser.py
from dataclasses import dataclass, field
from typing import List, Dict, Optional
import json

@dataclass
class FieldInfo:
    name: str
    field_type: str
    is_list: bool
    is_nullable: bool
    description: Optional[str] = None
    arguments: List[Dict] = field(default_factory=list)

@dataclass
class EntityInfo:
    name: str
    fields: List[FieldInfo]
    description: Optional[str] = None
    relationships: List[str] = field(default_factory=list)

class SchemaParser:
    def __init__(self, schema_path: str = "schema.json"):
        with open(schema_path) as f:
            self.schema = json.load(f)
        self.entities: Dict[str, EntityInfo] = {}
        self.relationships: List[tuple] = []
    
    def parse(self) -> Dict[str, EntityInfo]:
        """Extract all entities and their relationships."""
        for type_def in self.schema["types"]:
            # Skip internal GraphQL types
            if type_def["name"].startswith("__"):
                continue
            if type_def["kind"] != "OBJECT":
                continue
            
            entity = self._parse_entity(type_def)
            if entity:
                self.entities[entity.name] = entity
        
        self._discover_relationships()
        return self.entities
    
    def _parse_entity(self, type_def: dict) -> Optional[EntityInfo]:
        """Parse a single entity type."""
        fields = []
        if not type_def.get("fields"):
            return None
            
        for field_def in type_def["fields"]:
            field_info = FieldInfo(
                name=field_def["name"],
                field_type=self._resolve_type(field_def["type"]),
                is_list=self._is_list_type(field_def["type"]),
                is_nullable=self._is_nullable(field_def["type"]),
                description=field_def.get("description"),
                arguments=field_def.get("args", [])
            )
            fields.append(field_info)
        
        return EntityInfo(
            name=type_def["name"],
            fields=fields,
            description=type_def.get("description")
        )
    
    def _resolve_type(self, type_obj: dict) -> str:
        """Recursively resolve the base type name."""
        if type_obj.get("name"):
            return type_obj["name"]
        if type_obj.get("ofType"):
            return self._resolve_type(type_obj["ofType"])
        return "Unknown"
    
    def _is_list_type(self, type_obj: dict) -> bool:
        """Check if type is a list."""
        if type_obj.get("kind") == "LIST":
            return True
        if type_obj.get("ofType"):
            return self._is_list_type(type_obj["ofType"])
        return False
    
    def _is_nullable(self, type_obj: dict) -> bool:
        """Check if type is nullable."""
        return type_obj.get("kind") != "NON_NULL"
    
    def _discover_relationships(self):
        """Map relationships between entities."""
        entity_names = set(self.entities.keys())
        
        for entity_name, entity in self.entities.items():
            for field in entity.fields:
                if field.field_type in entity_names:
                    self.relationships.append(
                        (entity_name, field.name, field.field_type, field.is_list)
                    )
                    entity.relationships.append(field.field_type)
    
    def export_knowledge_base(self, filepath: str = "knowledge_base.json"):
        """Export structured knowledge base for LLM consumption."""
        kb = {
            "entities": {},
            "relationships": [],
            "computed_fields": {}
        }
        
        for name, entity in self.entities.items():
            kb["entities"][name] = {
                "description": entity.description,
                "fields": [
                    {
                        "name": f.name,
                        "type": f.field_type,
                        "is_list": f.is_list,
                        "description": f.description
                    }
                    for f in entity.fields
                ]
            }
        
        kb["relationships"] = [
            {
                "from": r[0],
                "field": r[1],
                "to": r[2],
                "is_many": r[3]
            }
            for r in self.relationships
        ]
        
        # Add SubQuery-specific computed fields
        kb["computed_fields"] = {
            "APY": {
                "formula": "(rewards / stake) * (365 / era_duration_days) * 100",
                "description": "Annual Percentage Yield for indexers/delegators",
                "required_fields": ["rewards", "stake", "era"]
            },
            "totalDelegation": {
                "formula": "SUM(delegator.amount) for indexer",
                "description": "Total amount delegated to an indexer"
            }
        }
        
        with open(filepath, "w") as f:
            json.dump(kb, f, indent=2)
        
        return kb

# Usage
if __name__ == "__main__":
    parser = SchemaParser()
    entities = parser.parse()
    kb = parser.export_knowledge_base()
    
    print(f"Discovered {len(entities)} entities")
    print(f"Found {len(parser.relationships)} relationships")