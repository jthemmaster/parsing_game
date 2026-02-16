import os
from dotenv import load_dotenv

load_dotenv()

# MongoDB Configuration
MONGODB_URI = os.getenv("MONGODB_URI", "mongodb://localhost:27017/")
DATABASE_NAME = os.getenv("DATABASE_NAME", "jobflow")

# CORS Configuration
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")

# API Configuration
API_HOST = os.getenv("API_HOST", "0.0.0.0")
API_PORT = int(os.getenv("API_PORT", "8000"))

# Local folder mode
LOCAL_RUNS_DIR = os.getenv(
    "LOCAL_RUNS_DIR", ""
)  # Path to runs_init/ directory (empty = disabled)
LOCAL_OUTPUT_FILE = os.getenv(
    "LOCAL_OUTPUT_FILE", "labeled_reactions.json"
)  # Output file for local labels
