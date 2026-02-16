# Parsing Game

Interactive web application for **manual reaction labeling** in molecular dynamics (MD) trajectories.

The project combines:
- a React + Three.js frontend for trajectory inspection and annotation
- a FastAPI backend for data loading/submission
- a local evaluation pipeline for reaction-parsing algorithms

## Why this project

Automated reaction parsing is noisy. This tool was built to create **high-quality, manually verified labels** that can be used to evaluate and improve parsing algorithms (for example with OpenEvolve workflows in `parsing_durchgespielt/`).

## Core Features

- **3D trajectory viewer** with frame scrubbing, atom selection, and bond editing workflow
- **Two data sources**:
  - `Local Folder Mode` (from `runs_init/{run_dir}/run.xyz`)
  - `MongoDB Mode` (existing database-backed workflow)
- **Manual reaction annotation**:
  - start/end frame
  - participant atoms
  - reactant/product connectivity
  - comments/labels
- **Progress tracking in local mode**:
  - completed run detection
  - progress bar and per-run status
- **Safe local persistence**:
  - writes labels to JSON with temp-file replacement
  - supports re-labeling an already labeled trajectory
- **Evaluator tooling** in `parsing_durchgespielt/` for scoring parser programs on labeled trajectories

## Screenshots

Add these files under `assets/screenshots/` to populate this section.

### 1) 3D Scene

![3D scene](assets/screenshots/01-3d-scene.png)

Main 3D trajectory viewer during labeling.

### 2) Manual Bond Assignment

![Manual bond assignment](assets/screenshots/02-manual-bond-assignment.png)

Reactant/product bond editing workflow for a selected reaction.

## Tech Stack

- **Frontend**: React, TypeScript, Vite, Zustand, React Three Fiber, Drei
- **Backend**: FastAPI, Pydantic, NumPy, PyMongo
- **Data**: Multi-frame XYZ trajectories + JSON reaction labels

## Repository Structure

```text
parsing_game/
├── src/                         # React frontend
├── backend/                     # FastAPI backend
├── parsing_durchgespielt/       # Parser/evaluator experiments and OpenEvolve setup
├── labeled_reactions.json       # Local output/ground truth labels
└── README.md
```

## Quick Start

### 1) Frontend

```bash
npm install
npm run dev
```

Frontend runs on `http://localhost:5173` by default.

### 2) Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python main.py
```

Backend runs on `http://localhost:8000` by default.

## Local Folder Mode Setup

In `backend/.env`:

```env
LOCAL_RUNS_DIR=/absolute/path/to/parsing_dataset/runs_init
LOCAL_OUTPUT_FILE=/absolute/path/to/parsing_dataset/labeled_reactions.json
FRONTEND_URL=http://localhost:5173
API_HOST=0.0.0.0
API_PORT=8000
```

Expected run layout:

```text
runs_init/
├── run_00000_xxxxxxxx/
│   └── run.xyz
├── run_00001_xxxxxxxx/
│   └── run.xyz
└── ...
```

### Labeling workflow

1. Start backend and frontend.
2. In the UI, choose **Data Source -> Local Folder**.
3. Select a run and click **Load Trajectory**.
4. Annotate reactions in the overlay workflow.
5. Click **Finish Trajectory** and submit.
6. The run is marked complete and stored in `LOCAL_OUTPUT_FILE`.

Notes:
- Submitting **0 reactions** is valid and represents a no-reaction trajectory.
- Re-submitting a run replaces its previous entry (useful for corrections).

## API Overview

- `GET /local/runs` -> list available runs + completion status
- `GET /local/trajectory/{run_dir_name}` -> `{positions, atomic_numbers, frame_count, run_dir}`
- `POST /local/submit` -> persist labeled reactions to local JSON

## Evaluating Parser Programs

From `parsing_durchgespielt/`:

```bash
python evaluate_program.py --program openevolve_output_long_1000/best/best_program.py
python error_dashboard.py --program openevolve_output_long_1000/best/best_program.py
```

This evaluates parser output against `labeled_reactions.json` and reports precision/recall/F1.

## Troubleshooting

- If Vite fails with module resolution errors, use an LTS Node version (`20` or `22`).
- If backend cannot load local runs, verify:
  - `LOCAL_RUNS_DIR` exists
  - each run directory contains `run.xyz`
  - `LOCAL_OUTPUT_FILE` path is writable

## Project Highlights

- Designed and implemented an end-to-end data-labeling workflow for MD reaction parsing.
- Built a dual-source backend (MongoDB and local dataset mode) with consistent API contracts.
- Added a structured local labeling flow with completion tracking and reliable file persistence.
- Integrated evaluator tooling to connect manual labels with parser benchmarking and iteration.

## Development Notes

This project was developed with AI-assisted engineering support, including GPT-5.2 Codex, and manually reviewed during implementation and testing.
