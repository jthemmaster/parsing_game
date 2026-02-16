/**
 * API client for backend server
 */
import type {
    ReactionOption, TrajectoryResponse, HealthResponse,
    SubmitReactionRequest, SubmitResponse,
    LocalRunOption, LocalSubmitRequest
} from '../types/backend';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

/**
 * Check if backend is online
 */
export async function checkHealth(): Promise<HealthResponse> {
    const response = await fetch(`${API_BASE_URL}/`);
    if (!response.ok) {
        throw new Error('Backend server is offline');
    }
    return response.json();
}

/**
 * Fetch list of unique reactions from database
 */
export async function fetchUniqueReactions(): Promise<ReactionOption[]> {
    const response = await fetch(`${API_BASE_URL}/reactions/unique`);

    if (!response.ok) {
        throw new Error(`Failed to fetch reactions: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Fetch trajectory data for a specific reaction
 */
export async function fetchTrajectory(
    sourceCollection: string,
    trajectoryId: string
): Promise<TrajectoryResponse> {
    const response = await fetch(
        `${API_BASE_URL}/trajectory/${sourceCollection}/${trajectoryId}`
    );

    if (!response.ok) {
        throw new Error(`Failed to fetch trajectory: ${response.statusText}`);
    }

    return response.json();
}

/**
 * Submit manually verified labels for a trajectory
 */
export async function submitTrajectoryLabels(payload: SubmitReactionRequest): Promise<SubmitResponse> {
    const response = await fetch(`${API_BASE_URL}/submit_trajectory_labels`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
    });

    if (!response.ok) {
        throw new Error(`Failed to submit labels: ${response.statusText}`);
    }

    return response.json();
}

// ---------------------------------------------------------------------------
// Local Folder Mode API
// ---------------------------------------------------------------------------

/**
 * Fetch list of available local runs with completion status
 */
export async function fetchLocalRuns(): Promise<LocalRunOption[]> {
    const response = await fetch(`${API_BASE_URL}/local/runs`);
    if (!response.ok) throw new Error(`Failed to fetch local runs: ${response.statusText}`);
    return response.json();
}

/**
 * Fetch trajectory data from a local run.xyz file
 */
export async function fetchLocalTrajectory(runDir: string): Promise<TrajectoryResponse & { run_dir: string }> {
    const response = await fetch(`${API_BASE_URL}/local/trajectory/${encodeURIComponent(runDir)}`);
    if (!response.ok) throw new Error(`Failed to fetch trajectory: ${response.statusText}`);
    return response.json();
}

/**
 * Submit labeled reactions to the local JSON file
 */
export async function submitLocalLabels(payload: LocalSubmitRequest): Promise<SubmitResponse> {
    const response = await fetch(`${API_BASE_URL}/local/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`Failed to submit labels: ${response.statusText}`);
    return response.json();
}
