# api.py
import os
from contextlib import asynccontextmanager
from typing import Optional

import uvicorn
from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel

from src.main import QueryResponse, Text2GraphQLSystem

load_dotenv()


# Lifespan manager
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    app.state.system = Text2GraphQLSystem(
        openai_api_key=os.environ["OPENAI_API_KEY"],
        graphql_endpoint=os.environ.get(
            "GRAPHQL_ENDPOINT", "https://api.subquery.network/sq/your-project"
        ),
    )
    yield
    # Shutdown (optional cleanup)
    app.state.system = None


app = FastAPI(
    title="Text-to-GraphQL API",
    description="Convert natural language to GraphQL queries for SubQuery Network",
    version="1.0.0",
    lifespan=lifespan,
)


# -----------------------------
# Models
# -----------------------------
class QueryRequest(BaseModel):
    question: str
    session_id: Optional[str] = None


class QueryResponseModel(BaseModel):
    query_id: str
    question: str
    graphql_query: str
    result: Optional[dict]
    confidence: float
    confidence_level: str
    execution_time_ms: float
    used_fallback: bool
    fallback_strategy: Optional[str]
    disclaimer: Optional[str]


class CorrectionRequest(BaseModel):
    query_id: str
    corrected_query: str


class FeedbackRequest(BaseModel):
    query_id: str
    rating: int  # 1-5
    comment: Optional[str] = None


# -----------------------------
# Endpoints
# -----------------------------
@app.post("/query", response_model=QueryResponseModel)
async def process_query(request: QueryRequest):
    system: Text2GraphQLSystem = app.state.system

    if not system:
        raise HTTPException(status_code=503, detail="System not initialized")

    try:
        response = system.query(request.question, request.session_id)

        return QueryResponseModel(
            query_id=response.query_id,
            question=response.user_question,
            graphql_query=response.graphql_query,
            result=response.result,
            confidence=response.confidence,
            confidence_level=response.confidence_level,
            execution_time_ms=response.execution_time_ms,
            used_fallback=response.used_fallback,
            fallback_strategy=response.fallback_strategy,
            disclaimer=response.disclaimer,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/correction")
async def submit_correction(
    request: CorrectionRequest, background_tasks: BackgroundTasks
):
    system: Text2GraphQLSystem = app.state.system

    if not system:
        raise HTTPException(status_code=503, detail="System not initialized")

    background_tasks.add_task(
        system.record_correction, request.query_id, request.corrected_query
    )

    return {"status": "Correction recorded", "query_id": request.query_id}


@app.post("/feedback")
async def submit_feedback(request: FeedbackRequest):
    if request.rating < 1 or request.rating > 5:
        raise HTTPException(status_code=400, detail="Rating must be 1-5")

    return {"status": "Feedback recorded", "query_id": request.query_id}


@app.get("/health")
async def health_check():
    return {"status": "healthy", "system_initialized": app.state.system is not None}


@app.get("/examples")
async def get_example_questions():
    return {
        "examples": [
            "Show me the top 10 indexers by total stake",
            "What is the current era?",
            "List all delegators for indexer [ID]",
            "What are the total rewards distributed in the last 5 eras?",
            "Find indexers with commission rate below 10%",
            "Show me the average APY across all active indexers",
            "How many delegators does the top indexer have?",
            "What was the total stake in era 100?",
        ]
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
