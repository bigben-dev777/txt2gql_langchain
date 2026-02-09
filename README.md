## 🚀 Quick Start Guide

### Step-by-Step Deployment

```bash
# 1. Clone and setup
git clone <your-repo>
cd text2graphql

# 2. Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set environment variables
export OPENAI_API_KEY="your-openai-key"
export GRAPHQL_ENDPOINT="https://api.subquery.network/sq/your-project"

# 5. Build the corpus (Phase 1-4)
python scripts/build_corpus.py

# 6. Validate and filter
python scripts/validate_corpus.py

# 7. Index vectors
python scripts/index_vectors.py

# 8. Run the system
python -m src.main --interactive

# Or run as API
uvicorn api.api:app --reload
```

---

## 📊 Success Metrics & Monitoring

Track these metrics to ensure system health:

| Metric | Target | Measurement Method |
|--------|--------|-------------------|
| **Syntax Validity** | >98% | Parse generated queries before execution |
| **Semantic Accuracy** | >95% | User feedback + automated semantic checks |
| **Execution Success** | >99% | Track execution results |
| **Latency (P95)** | <2s | End-to-end timing |
| **User Correction Rate** | <5% | Feedback loop data |
| **Fallback Usage** | <10% | Track fallback triggers |
