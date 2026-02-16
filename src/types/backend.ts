export interface ReactionOption {
    smiles: string;
    count: number;
    example_trajectory_id: string;
    source_collection: string;
}

export interface TrajectoryResponse {
    positions: number[][][]; // [frame][atom][xyz]
    atomic_numbers: number[];
    frame_count: number;
}

export interface HealthResponse {
    status: string;
    message: string;
    database: string;
}

export interface ReactionItem {
    start_idx: number;
    end_idx: number;
    participants: number[];
    reactant_connectivity: number[][];
    product_connectivity: number[][];
    label: string;
    comments: string;
}

export interface SubmitReactionRequest {
    trajectory_id: string;
    source_collection: string;
    reaction_smiles: string;
    reactions: ReactionItem[];
}

export interface SubmitResponse {
    status: string;
    message: string;
    upserted_count?: number;
    total_labeled_runs?: number;
}

// --- Local Folder Mode Types ---

export interface LocalRunOption {
    run_dir: string;
    labeled: boolean;
    n_parser_reactions: number;
}

export interface LocalSubmitRequest {
    run_dir: string;
    reactions: ReactionItem[];
}
