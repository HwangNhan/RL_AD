from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import json
import pandas as pd
from pathlib import Path

app = FastAPI()

# Allow CORS for local frontend dev
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = BASE_DIR / "runs" / "member3_multipath" / "seed_42" / "artifacts"
DATASETS_DIR = BASE_DIR / "datasets"

@app.get("/api/metrics")
def get_metrics():
    """Returns the evaluation report."""
    eval_file = ARTIFACTS_DIR / "evaluation.json"
    if eval_file.exists():
        with eval_file.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {"error": "evaluation.json not found"}

@app.get("/api/training-episodes")
def get_training_episodes():
    """Returns the training episodes CSV as JSON."""
    csv_file = ARTIFACTS_DIR / "training_episodes.csv"
    if csv_file.exists():
        df = pd.read_csv(csv_file)
        return df.to_dict(orient="records")
    return {"error": "training_episodes.csv not found"}

@app.get("/api/graph")
def get_graph():
    """Returns the synthetic graph dataset."""
    graph_file = DATASETS_DIR / "ad_graph_synthetic.json"
    if graph_file.exists():
        with graph_file.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {"error": "ad_graph_synthetic.json not found"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
