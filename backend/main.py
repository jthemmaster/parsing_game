"""
FastAPI backend for Molecular Labeling Game.
Serves real molecular dynamics data from MongoDB and local XYZ folders.
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pymongo import MongoClient
from typing import List, Dict, Any
from pathlib import Path
import json
import config
from utils.data_loader import get_trajectory_data, parse_xyz_trajectory
from pydantic import BaseModel
from datetime import datetime
from bson import ObjectId


# Initialize FastAPI app
app = FastAPI(
    title="Molecular Labeling Game API",
    description="Backend API for serving molecular dynamics trajectories",
    version="1.0.0",
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[config.FRONTEND_URL, "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MongoDB connection
client = MongoClient(config.MONGODB_URI)
db = client[config.DATABASE_NAME]


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "status": "online",
        "message": "Molecular Labeling Game API",
        "database": config.DATABASE_NAME,
    }


@app.get("/reactions/unique")
async def get_unique_reactions() -> List[Dict[str, Any]]:
    """
    Get unique reactions from the database.

    Returns a list of unique SMILES strings with counts and example trajectories.
    """
    try:
        reactions_col = db["reactions"]
        parsing_col = db["parsing_dataset"]

        # Get list of already labeled reaction SMILES
        labeled_smiles = parsing_col.distinct(
            "reaction_smiles", {"manual_verified": True}
        )

        # Aggregation pipeline
        pipeline = [
            {"$match": {"smiles": {"$nin": labeled_smiles}}},
            {
                "$group": {
                    "_id": "$smiles",
                    "count": {"$sum": 1},
                    "example_trajectory_id": {"$first": "$trajectory_id"},
                    "source_collection": {"$first": "$source_collection"},
                }
            },
            {"$sort": {"count": -1}},
            {
                "$project": {
                    "_id": 0,
                    "smiles": "$_id",
                    "count": 1,
                    "example_trajectory_id": {"$toString": "$example_trajectory_id"},
                    "source_collection": 1,
                }
            },
        ]

        results = list(reactions_col.aggregate(pipeline))
        return results

    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error fetching reactions: {str(e)}"
        )


@app.get("/trajectory/{source_collection}/{trajectory_id}")
async def get_trajectory(source_collection: str, trajectory_id: str) -> Dict[str, Any]:
    """
    Get trajectory data for a specific reaction.

    Args:
        source_collection: Name of the source collection (e.g., 'al', 'al1')
        trajectory_id: MongoDB ObjectId of the trajectory

    Returns:
        Dictionary with positions, atomic_numbers, and frame_count
    """
    try:
        # Load trajectory data using data loader
        positions, atomic_numbers = get_trajectory_data(
            db, source_collection, trajectory_id
        )

        if positions is None or atomic_numbers is None:
            raise HTTPException(
                status_code=404,
                detail=f"Trajectory not found: {source_collection}/{trajectory_id}",
            )

        return {
            "positions": positions,
            "atomic_numbers": atomic_numbers,
            "frame_count": len(positions),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Error fetching trajectory: {str(e)}"
        )


class ReactionItem(BaseModel):
    start_idx: int
    end_idx: int
    participants: List[int]
    reactant_connectivity: List[List[int]]
    product_connectivity: List[List[int]]
    label: str = ""
    comments: str = ""


class SubmitReactionRequest(BaseModel):
    trajectory_id: str
    source_collection: str
    reaction_smiles: str
    reactions: List[ReactionItem]


@app.post("/submit_trajectory_labels")
async def submit_trajectory_labels(payload: SubmitReactionRequest):
    """
    Submit manually verified labels for a trajectory.
    Upserts into the 'parsing_dataset' collection.
    """
    try:
        parsing_col = db["parsing_dataset"]

        # Validate trajectory_id format
        if not ObjectId.is_valid(payload.trajectory_id):
            raise HTTPException(status_code=400, detail="Invalid trajectory_id format")

        results = []

        for reaction in payload.reactions:
            # Create document structure
            doc = reaction.dict()
            doc["trajectory_id"] = ObjectId(payload.trajectory_id)
            doc["source_collection"] = payload.source_collection
            doc["reaction_smiles"] = payload.reaction_smiles
            doc["manual_verified"] = True
            doc["created_at"] = datetime.now()

            # Filter for upsert (prevent duplicates for same reaction instance)
            filter_query = {
                "trajectory_id": doc["trajectory_id"],
                "start_idx": doc["start_idx"],
                "end_idx": doc["end_idx"],
                "participants": doc["participants"],
            }

            # Upsert
            result = parsing_col.update_one(filter_query, {"$set": doc}, upsert=True)
            results.append(result.modified_count + (1 if result.upserted_id else 0))

        return {
            "status": "success",
            "message": f"Processed {len(payload.reactions)} reactions",
            "upserted_count": sum(results),
        }

    except Exception as e:
        print(f"Error submitting labels: {e}")
        raise HTTPException(
            status_code=500, detail=f"Error submitting labels: {str(e)}"
        )


# ---------------------------------------------------------------------------
# Local Folder Endpoints
# ---------------------------------------------------------------------------


@app.get("/local/runs")
async def get_local_runs() -> List[Dict[str, Any]]:
    """Scan LOCAL_RUNS_DIR for available run directories and their completion status."""
    if not config.LOCAL_RUNS_DIR:
        raise HTTPException(status_code=400, detail="LOCAL_RUNS_DIR not configured")

    runs_dir = Path(config.LOCAL_RUNS_DIR)
    if not runs_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Directory not found: {runs_dir}")

    # Load existing labels to track completion
    labeled_runs: set[str] = set()
    output_path = Path(config.LOCAL_OUTPUT_FILE)
    if output_path.exists():
        try:
            with open(output_path, "r") as f:
                existing = json.load(f)
            labeled_runs = {entry["run_dir"] for entry in existing}
        except Exception:
            pass  # If corrupt, treat as empty

    # Scan for run directories containing run.xyz
    runs = []
    for run_dir in sorted(runs_dir.iterdir()):
        if run_dir.is_dir() and (run_dir / "run.xyz").exists():
            run_name = run_dir.name

            # Optionally read reactions.json for reference info
            n_parser_reactions = 0
            reactions_file = run_dir / "reactions.json"
            if reactions_file.exists():
                try:
                    with open(reactions_file, "r") as f:
                        rdata = json.load(f)
                    n_parser_reactions = rdata.get("n_reactions", 0)
                except Exception:
                    pass

            runs.append(
                {
                    "run_dir": run_name,
                    "labeled": run_name in labeled_runs,
                    "n_parser_reactions": n_parser_reactions,
                }
            )

    return runs


@app.get("/local/trajectory/{run_dir_name}")
async def get_local_trajectory(run_dir_name: str) -> Dict[str, Any]:
    """Load a trajectory from a local run.xyz file."""
    if not config.LOCAL_RUNS_DIR:
        raise HTTPException(status_code=400, detail="LOCAL_RUNS_DIR not configured")

    runs_dir = Path(config.LOCAL_RUNS_DIR).resolve()
    xyz_path = (runs_dir / run_dir_name / "run.xyz").resolve()

    # Guard against path traversal (e.g. run_dir_name = "../../etc")
    if not str(xyz_path).startswith(str(runs_dir)):
        raise HTTPException(status_code=400, detail="Invalid run directory name")

    if not xyz_path.exists():
        raise HTTPException(
            status_code=404, detail=f"run.xyz not found in {run_dir_name}"
        )

    positions, atomic_numbers = parse_xyz_trajectory(str(xyz_path))

    if positions is None or atomic_numbers is None:
        raise HTTPException(status_code=500, detail="Failed to parse trajectory")

    return {
        "positions": positions,
        "atomic_numbers": atomic_numbers,
        "frame_count": len(positions),
        "run_dir": run_dir_name,
    }


class LocalSubmitRequest(BaseModel):
    run_dir: str
    reactions: List[ReactionItem]  # Reuse existing ReactionItem model


@app.post("/local/submit")
async def submit_local_labels(payload: LocalSubmitRequest):
    """Append labeled reactions to a local JSON file."""
    output_path = Path(config.LOCAL_OUTPUT_FILE)

    # Load existing data
    existing: List[Dict[str, Any]] = []
    if output_path.exists():
        try:
            with open(output_path, "r") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    # Remove any previous entry for this run (allow re-labeling)
    existing = [e for e in existing if e["run_dir"] != payload.run_dir]

    # Add new entry
    entry = {
        "run_dir": payload.run_dir,
        "n_reactions": len(payload.reactions),
        "labeled_at": datetime.now().isoformat(),
        "reactions": [r.dict() for r in payload.reactions],
    }
    existing.append(entry)

    # Write back (atomic-ish: write to temp then rename)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp")
    with open(tmp_path, "w") as f:
        json.dump(existing, f, indent=2)
    tmp_path.replace(output_path)

    return {
        "status": "success",
        "message": f"Saved {len(payload.reactions)} reactions for {payload.run_dir}",
        "total_labeled_runs": len(existing),
    }


@app.on_event("shutdown")
async def shutdown_event():
    """Close MongoDB connection on shutdown."""
    client.close()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=config.API_HOST, port=config.API_PORT, reload=True)
