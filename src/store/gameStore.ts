import { create } from 'zustand';
import { generateTrajectory, type Trajectory } from '../data/mockData';
import { fetchUniqueReactions, fetchTrajectory, submitTrajectoryLabels, fetchLocalRuns, fetchLocalTrajectory, submitLocalLabels } from '../api/backend';
import { convertBackendTrajectory } from '../utils/trajectoryConverter';
import type { ReactionOption, SubmitReactionRequest, LocalRunOption, LocalSubmitRequest } from '../types/backend';

export interface Reaction {
    start_idx: number;
    end_idx: number;
    participants: number[];
    reactant_connectivity: number[][];
    product_connectivity: number[][];
    comments: string;
}

export type LabelingStage = 'SELECTION' | 'REACTANT' | 'PRODUCT';

interface GameState {
    trajectory: Trajectory;
    currentFrame: number;
    isPlaying: boolean;

    // Labeling State
    labelingStage: LabelingStage;
    selectedAtoms: number[];
    labelingStartFrame: number | null;
    labelingEndFrame: number | null;
    labelingComment: string;

    // Manual Connectivity State
    tempReactantConnectivity: number[][];
    tempProductConnectivity: number[][];
    activeBondStartAtom: number | null;

    // Measurement State
    measuredPairs: number[][];
    measurementStartAtom: number | null;

    // Visual Settings
    areAtomsVisible: boolean;

    detectedReactions: Reaction[];
    score: number;

    // Backend State
    availableReactions: ReactionOption[];
    selectedReaction: ReactionOption | null;
    isLoadingReactions: boolean;
    isLoadingTrajectory: boolean;
    isSubmitting: boolean;
    backendError: string | null;

    // Local Mode State
    mode: 'mongodb' | 'local';
    localRuns: LocalRunOption[];
    selectedLocalRun: LocalRunOption | null;
    isLoadingLocalRuns: boolean;

    // Actions
    setFrame: (frame: number) => void;
    togglePlay: () => void;
    selectAtom: (atomId: number) => void;

    // Labeling Workflow Actions
    startLabeling: () => void;
    confirmReactants: () => void;
    toggleBond: (atomId: number) => void;
    cancelLabeling: () => void;

    setLabelingStart: () => void;
    setLabelingEnd: () => void;
    setLabelingComment: (comment: string) => void;
    commitReaction: () => void;
    nextFrame: () => void;
    prevFrame: () => void;

    // Backend Actions
    loadReactions: () => Promise<void>;
    selectReaction: (reaction: ReactionOption) => void;
    loadTrajectoryFromBackend: () => Promise<void>;
    submitLabels: () => Promise<void>;
    useMockData: () => void;

    // Local Mode Actions
    setMode: (mode: 'mongodb' | 'local') => void;
    loadLocalRuns: () => Promise<void>;
    selectLocalRun: (run: LocalRunOption) => void;
    loadLocalTrajectory: () => Promise<void>;
    submitLocalLabels: () => Promise<void>;

    toggleAtomVisibility: () => void;
}



// Helper to check if bond exists
const hasBond = (connectivity: number[][], id1: number, id2: number) => {
    return connectivity.some(pair =>
        (pair[0] === id1 && pair[1] === id2) || (pair[0] === id2 && pair[1] === id1)
    );
};

// Helper to remove bond
const removeBond = (connectivity: number[][], id1: number, id2: number) => {
    return connectivity.filter(pair =>
        !((pair[0] === id1 && pair[1] === id2) || (pair[0] === id2 && pair[1] === id1))
    );
};

// Shared state reset applied when loading any new trajectory
const FRESH_LABELING_STATE = {
    currentFrame: 0,
    isPlaying: false,
    detectedReactions: [] as Reaction[],
    labelingStage: 'SELECTION' as const,
    selectedAtoms: [] as number[],
    labelingStartFrame: null,
    labelingEndFrame: null,
    labelingComment: '',
    tempReactantConnectivity: [] as number[][],
    tempProductConnectivity: [] as number[][],
    activeBondStartAtom: null,
    measuredPairs: [] as number[][],
    measurementStartAtom: null,
    score: 0,
};

export const useGameStore = create<GameState>((set, get) => ({
    trajectory: generateTrajectory(),
    currentFrame: 0,
    isPlaying: false,

    labelingStage: 'SELECTION',
    selectedAtoms: [],
    labelingStartFrame: null,
    labelingEndFrame: null,
    labelingComment: '',

    tempReactantConnectivity: [],
    tempProductConnectivity: [],
    activeBondStartAtom: null,

    measuredPairs: [],
    measurementStartAtom: null,

    areAtomsVisible: true,

    detectedReactions: [],
    score: 0,

    // Backend State
    availableReactions: [],
    selectedReaction: null,
    isLoadingReactions: false,
    isLoadingTrajectory: false,
    isSubmitting: false,
    backendError: null,

    // Local Mode State
    mode: 'local',  // Default to local mode for parsing dataset workflow
    localRuns: [],
    selectedLocalRun: null,
    isLoadingLocalRuns: false,

    setFrame: (frame) => set({ currentFrame: frame }),

    togglePlay: () => set((state) => ({ isPlaying: !state.isPlaying })),

    selectAtom: (atomId) => {
        const state = get();

        // Measurement Logic (Independent of labeling stage)
        if (state.measurementStartAtom === null) {
            set({ measurementStartAtom: atomId });
        } else {
            if (state.measurementStartAtom !== atomId) {
                // Toggle measurement pair
                const pair = [state.measurementStartAtom, atomId].sort((a, b) => a - b);
                const existingIndex = state.measuredPairs.findIndex(
                    p => p[0] === pair[0] && p[1] === pair[1]
                );

                let newMeasuredPairs;
                if (existingIndex >= 0) {
                    // Remove if exists
                    newMeasuredPairs = state.measuredPairs.filter((_, i) => i !== existingIndex);
                } else {
                    // Add if not exists
                    newMeasuredPairs = [...state.measuredPairs, pair];
                }
                set({ measuredPairs: newMeasuredPairs, measurementStartAtom: null });
            } else {
                // Clicked same atom, maybe reset? Or just keep it selected as start.
                // Let's reset to allow re-starting measurement from another atom if desired, 
                // or just do nothing. User said "clicking one atom and than another".
                // If I click A then A, it's not a pair. 
                // Let's reset measurement start if clicked again, acting as a cancel for measurement start.
                set({ measurementStartAtom: null });
            }
        }

        // Existing Selection/Labeling Logic
        // If in SELECTION stage, toggle selection
        if (state.labelingStage === 'SELECTION') {
            set((prev) => {
                const selected = prev.selectedAtoms.includes(atomId)
                    ? prev.selectedAtoms.filter(id => id !== atomId)
                    : [...prev.selectedAtoms, atomId];
                return { selectedAtoms: selected };
            });
        }
        // If in REACTANT or PRODUCT stage, handle bond toggling
        else if (state.labelingStage === 'REACTANT' || state.labelingStage === 'PRODUCT') {
            state.toggleBond(atomId);
        }
    },

    startLabeling: () => set((state) => {
        if (state.selectedAtoms.length < 2) return state;
        return {
            labelingStage: 'REACTANT',
            labelingStartFrame: null, // Don't set yet - will be set when confirming reactants
            tempReactantConnectivity: [], // Start fresh
            activeBondStartAtom: null
        };
    }),

    confirmReactants: () => set((state) => ({
        labelingStage: 'PRODUCT',
        labelingStartFrame: state.currentFrame, // NOW set start frame at current frame
        labelingEndFrame: null, // Don't set yet - will be set when committing
        tempProductConnectivity: [],
        activeBondStartAtom: null
    })),

    toggleBond: (atomId) => {
        const state = get();
        const { activeBondStartAtom, labelingStage, tempReactantConnectivity, tempProductConnectivity } = state;

        if (activeBondStartAtom === null) {
            // Start a new bond
            set({ activeBondStartAtom: atomId });
        } else if (activeBondStartAtom === atomId) {
            // Cancel if clicked same atom
            set({ activeBondStartAtom: null });
        } else {
            // Complete bond
            const isReactant = labelingStage === 'REACTANT';
            const currentConnectivity = isReactant ? tempReactantConnectivity : tempProductConnectivity;

            let newConnectivity;
            if (hasBond(currentConnectivity, activeBondStartAtom, atomId)) {
                newConnectivity = removeBond(currentConnectivity, activeBondStartAtom, atomId);
            } else {
                newConnectivity = [...currentConnectivity, [activeBondStartAtom, atomId]];
            }

            if (isReactant) {
                set({ tempReactantConnectivity: newConnectivity, activeBondStartAtom: null });
            } else {
                set({ tempProductConnectivity: newConnectivity, activeBondStartAtom: null });
            }
        }
    },

    cancelLabeling: () => set({
        labelingStage: 'SELECTION',
        selectedAtoms: [],
        labelingStartFrame: null,
        labelingEndFrame: null,
        tempReactantConnectivity: [],
        tempProductConnectivity: [],
        activeBondStartAtom: null
    }),

    setLabelingStart: () => set((state) => ({ labelingStartFrame: state.currentFrame })),
    setLabelingEnd: () => set((state) => ({ labelingEndFrame: state.currentFrame })),
    setLabelingComment: (comment) => set({ labelingComment: comment }),

    commitReaction: () => set((state) => {
        // Set end frame at current frame when committing
        const endFrame = state.currentFrame;

        if (
            state.labelingStartFrame === null
        ) {
            return state; // Need start frame to be set
        }
        const {
            selectedAtoms,
            labelingStartFrame,
            labelingComment,
            tempReactantConnectivity,
            tempProductConnectivity
        } = state;

        // In manual mode, we use the temp connectivities

        const newReaction: Reaction = {
            start_idx: labelingStartFrame,
            end_idx: endFrame,
            participants: [...selectedAtoms],
            reactant_connectivity: [...tempReactantConnectivity],
            product_connectivity: [...tempProductConnectivity],
            comments: labelingComment,
        };

        return {
            detectedReactions: [...state.detectedReactions, newReaction],
            selectedAtoms: [],
            labelingStage: 'SELECTION',
            labelingStartFrame: null,
            labelingEndFrame: null,
            labelingComment: '',
            tempReactantConnectivity: [],
            tempProductConnectivity: [],
            activeBondStartAtom: null,
            score: state.score + 1000,
        };
    }),

    nextFrame: () => set((state) => {
        const next = state.currentFrame + 1;
        if (next >= state.trajectory.length) {
            return { isPlaying: false, currentFrame: 0 };
        }
        return { currentFrame: next };
    }),

    prevFrame: () => set((state) => ({
        currentFrame: Math.max(state.currentFrame - 1, 0)
    })),

    // Backend Actions
    loadReactions: async () => {
        set({ isLoadingReactions: true, backendError: null });
        try {
            const reactions = await fetchUniqueReactions();
            set({ availableReactions: reactions, isLoadingReactions: false });
        } catch (error) {
            set({
                backendError: error instanceof Error ? error.message : 'Failed to load reactions',
                isLoadingReactions: false
            });
        }
    },

    selectReaction: (reaction) => set({ selectedReaction: reaction }),

    loadTrajectoryFromBackend: async () => {
        const state = get();
        if (!state.selectedReaction) {
            set({ backendError: 'No reaction selected' });
            return;
        }

        set({ isLoadingTrajectory: true, backendError: null });
        try {
            const data = await fetchTrajectory(
                state.selectedReaction.source_collection,
                state.selectedReaction.example_trajectory_id
            );
            const trajectory = convertBackendTrajectory(data);
            set({
                trajectory,
                isLoadingTrajectory: false,
                ...FRESH_LABELING_STATE,
            });
        } catch (error) {
            set({
                backendError: error instanceof Error ? error.message : 'Failed to load trajectory',
                isLoadingTrajectory: false
            });
        }
    },

    submitLabels: async () => {
        const state = get();
        if (!state.selectedReaction) {
            set({ backendError: 'No source reaction selected' });
            return;
        }

        set({ isSubmitting: true, backendError: null });

        try {
            const payload: SubmitReactionRequest = {
                trajectory_id: state.selectedReaction.example_trajectory_id,
                source_collection: state.selectedReaction.source_collection,
                reaction_smiles: state.selectedReaction.smiles,
                reactions: state.detectedReactions.map(r => ({
                    start_idx: r.start_idx,
                    end_idx: r.end_idx,
                    participants: r.participants,
                    reactant_connectivity: r.reactant_connectivity,
                    product_connectivity: r.product_connectivity,
                    label: "Manually Verified", // Or derive from connectivity
                    comments: r.comments
                }))
            };

            await submitTrajectoryLabels(payload);
            set({ isSubmitting: false });
            // Optionally clear detected reactions or show success?
            // For now just stop submitting state.

        } catch (error) {
            set({
                backendError: error instanceof Error ? error.message : 'Failed to submit labels',
                isSubmitting: false
            });
            throw error; // Re-throw to let UI handle success/failure feedback if needed
        }
    },

    useMockData: () => set({
        trajectory: generateTrajectory(),
        currentFrame: 0,
        selectedReaction: null
    }),

    // --- Local Mode Actions ---
    setMode: (mode) => set({ mode }),

    loadLocalRuns: async () => {
        set({ isLoadingLocalRuns: true, backendError: null });
        try {
            const runs = await fetchLocalRuns();
            set({ localRuns: runs, isLoadingLocalRuns: false });
        } catch (error) {
            set({
                backendError: error instanceof Error ? error.message : 'Failed to load local runs',
                isLoadingLocalRuns: false
            });
        }
    },

    selectLocalRun: (run) => set({ selectedLocalRun: run }),

    loadLocalTrajectory: async () => {
        const state = get();
        if (!state.selectedLocalRun) {
            set({ backendError: 'No run selected' });
            return;
        }

        set({ isLoadingTrajectory: true, backendError: null });
        try {
            const data = await fetchLocalTrajectory(state.selectedLocalRun.run_dir);
            const trajectory = convertBackendTrajectory(data);
            set({
                trajectory,
                isLoadingTrajectory: false,
                ...FRESH_LABELING_STATE,
            });
        } catch (error) {
            set({
                backendError: error instanceof Error ? error.message : 'Failed to load trajectory',
                isLoadingTrajectory: false
            });
        }
    },

    submitLocalLabels: async () => {
        const state = get();
        if (!state.selectedLocalRun) {
            set({ backendError: 'No run selected' });
            return;
        }

        set({ isSubmitting: true, backendError: null });
        try {
            const payload: LocalSubmitRequest = {
                run_dir: state.selectedLocalRun.run_dir,
                reactions: state.detectedReactions.map(r => ({
                    start_idx: r.start_idx,
                    end_idx: r.end_idx,
                    participants: r.participants,
                    reactant_connectivity: r.reactant_connectivity,
                    product_connectivity: r.product_connectivity,
                    label: "Manually Verified",
                    comments: r.comments,
                })),
            };
            await submitLocalLabels(payload);

            // Mark run as labeled in the local list and auto-advance
            set((prev) => {
                const updatedRuns = prev.localRuns.map(r =>
                    r.run_dir === state.selectedLocalRun!.run_dir
                        ? { ...r, labeled: true }
                        : r
                );
                // Find next unlabeled run
                const currentIndex = updatedRuns.findIndex(r => r.run_dir === state.selectedLocalRun!.run_dir);
                const remaining = updatedRuns.slice(currentIndex + 1).concat(updatedRuns.slice(0, currentIndex));
                const nextRun = remaining.find(r => !r.labeled) || null;
                return {
                    isSubmitting: false,
                    localRuns: updatedRuns,
                    selectedLocalRun: nextRun,
                    detectedReactions: [],
                };
            });

            // Auto-load next trajectory if there is one
            const nextState = get();
            if (nextState.selectedLocalRun) {
                await nextState.loadLocalTrajectory();
            }
        } catch (error) {
            set({
                backendError: error instanceof Error ? error.message : 'Failed to submit labels',
                isSubmitting: false
            });
            throw error; // Re-throw so SubmitModal can distinguish success from failure
        }
    },

    toggleAtomVisibility: () => set((state) => ({ areAtomsVisible: !state.areAtomsVisible }))
}));
