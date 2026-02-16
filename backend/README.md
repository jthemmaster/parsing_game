# Molecular Labeling Game - Backend

FastAPI backend for serving molecular dynamics trajectories from MongoDB.

## Setup

### 1. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Configure MongoDB Connection

Copy the example environment file and fill in your MongoDB credentials:

```bash
cp .env.example .env
```

Edit `.env` with your MongoDB connection details:

```env
MONGODB_URI=mongodb://your-mongodb-uri
DATABASE_NAME=jobflow
FRONTEND_URL=http://localhost:5173
```

### 3. Run the Server

```bash
python main.py
```

Or using uvicorn directly:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The API will be available at `http://localhost:8000`

## API Endpoints

### GET `/`
Health check endpoint.

**Response:**
```json
{
  "status": "online",
  "message": "Molecular Labeling Game API",
  "database": "jobflow"
}
```

### GET `/reactions/unique`
Get list of unique reactions.

**Response:**
```json
[
  {
    "smiles": "C=O...>>...",
    "count": 42,
    "example_trajectory_id": "507f1f77bcf86cd799439011",
    "source_collection": "al"
  }
]
```

### GET `/trajectory/{source_collection}/{trajectory_id}`
Get trajectory data for a specific reaction.

**Parameters:**
- `source_collection`: Collection name (e.g., "al", "al1", "al2")
- `trajectory_id`: MongoDB ObjectId

**Response:**
```json
{
  "positions": [[[x, y, z], ...], ...],
  "atomic_numbers": [1, 8, 1, ...],
  "frame_count": 200
}
```

## Database Structure

The backend expects a MongoDB database with the following structure:

**Layer A - Menu**: `reactions` collection
- Fields: `smiles`, `trajectory_id`, `source_collection`

**Layer B - Metadata**: Dynamic collections (`al`, `al1`, `al2`, etc.)
- Contains documents with `output` field

**Layer C - Data**: GridFS or direct storage
- GridFS: `output.atoms_store` with `file_id` and `bucket`
- Direct: `output.atoms` list of dicts with `positions` and `numbers`

## Development

API documentation is automatically available at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
