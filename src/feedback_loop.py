# feedback_loop.py
from dataclasses import dataclass
from datetime import datetime
from typing import Optional, List
import json
import sqlite3

@dataclass
class QueryFeedback:
    query_id: str
    user_question: str
    generated_query: str
    execution_success: bool
    user_correction: Optional[str]
    rating: Optional[int]  # 1-5
    timestamp: datetime
    session_id: str

class FeedbackCollector:
    """Collect and store user feedback for continuous improvement."""
    
    def __init__(self, db_path: str = "feedback.db"):
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """Initialize SQLite database for feedback."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS feedback (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query_id TEXT UNIQUE,
                user_question TEXT,
                generated_query TEXT,
                execution_success BOOLEAN,
                user_correction TEXT,
                rating INTEGER,
                timestamp DATETIME,
                session_id TEXT,
                processed BOOLEAN DEFAULT FALSE
            )
        """)
        
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS corrections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                original_question TEXT,
                original_query TEXT,
                corrected_query TEXT,
                correction_type TEXT,
                created_at DATETIME
            )
        """)
        
        conn.commit()
        conn.close()
    
    def record_feedback(self, feedback: QueryFeedback):
        """Store feedback in database."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT OR REPLACE INTO feedback 
            (query_id, user_question, generated_query, execution_success, 
             user_correction, rating, timestamp, session_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            feedback.query_id,
            feedback.user_question,
            feedback.generated_query,
            feedback.execution_success,
            feedback.user_correction,
            feedback.rating,
            feedback.timestamp.isoformat(),
            feedback.session_id
        ))
        
        conn.commit()
        conn.close()
    
    def get_corrections_for_retraining(self) -> List[dict]:
        """Get user corrections to add to training corpus."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT user_question, user_correction, generated_query
            FROM feedback
            WHERE user_correction IS NOT NULL
            AND processed = FALSE
        """)
        
        corrections = []
        for row in cursor.fetchall():
            corrections.append({
                "natural_language": row[0],
                "graphql_query": row[1],  # User's corrected query
                "original_generated": row[2],
                "source": "user_correction"
            })
        
        conn.close()
        return corrections
    
    def get_failure_patterns(self) -> dict:
        """Analyze common failure patterns."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Get failed queries
        cursor.execute("""
            SELECT user_question, generated_query
            FROM feedback
            WHERE execution_success = FALSE
        """)
        
        failures = cursor.fetchall()
        conn.close()
        
        # Simple pattern analysis
        patterns = {
            "field_errors": [],
            "syntax_errors": [],
            "empty_results": [],
            "timeout": []
        }
        
        # Would need more sophisticated analysis in production
        return {
            "total_failures": len(failures),
            "patterns": patterns
        }
    
    def export_for_retraining(self, output_path: str = "retraining_data.json"):
        """Export validated corrections for corpus update."""
        corrections = self.get_corrections_for_retraining()
        
        with open(output_path, "w") as f:
            json.dump(corrections, f, indent=2)
        
        # Mark as processed
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            UPDATE feedback SET processed = TRUE
            WHERE user_correction IS NOT NULL
        """)
        conn.commit()
        conn.close()
        
        return len(corrections)