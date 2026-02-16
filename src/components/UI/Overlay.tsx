import { useGameStore } from '../../store/gameStore';
import { CheckCircle } from 'lucide-react';
import { useEffect, useState, useRef } from 'react';
import { SubmitModal } from './SubmitModal';

export const Overlay = () => {
    const score = useGameStore((state) => state.score);
    const detectedReactions = useGameStore((state) => state.detectedReactions);
    const labelingStage = useGameStore((state) => state.labelingStage);
    const startLabeling = useGameStore((state) => state.startLabeling);
    const confirmReactants = useGameStore((state) => state.confirmReactants);
    const cancelLabeling = useGameStore((state) => state.cancelLabeling);
    const selectedAtoms = useGameStore((state) => state.selectedAtoms);
    const commitReaction = useGameStore((state) => state.commitReaction);
    const labelingComment = useGameStore((state) => state.labelingComment);
    const setLabelingComment = useGameStore((state) => state.setLabelingComment);
    const areAtomsVisible = useGameStore((state) => state.areAtomsVisible);
    const toggleAtomVisibility = useGameStore((state) => state.toggleAtomVisibility);

    // Backend state
    const availableReactions = useGameStore((state) => state.availableReactions);
    const selectedReaction = useGameStore((state) => state.selectedReaction);
    const isLoadingReactions = useGameStore((state) => state.isLoadingReactions);
    const isLoadingTrajectory = useGameStore((state) => state.isLoadingTrajectory);
    const backendError = useGameStore((state) => state.backendError);

    // Backend actions
    const loadReactions = useGameStore((state) => state.loadReactions);
    const selectReaction = useGameStore((state) => state.selectReaction);
    const loadTrajectoryFromBackend = useGameStore((state) => state.loadTrajectoryFromBackend);
    const useMockData = useGameStore((state) => state.useMockData);

    // Local mode state
    const mode = useGameStore((state) => state.mode);
    const setMode = useGameStore((state) => state.setMode);
    const localRuns = useGameStore((state) => state.localRuns);
    const selectedLocalRun = useGameStore((state) => state.selectedLocalRun);
    const isLoadingLocalRuns = useGameStore((state) => state.isLoadingLocalRuns);
    const loadLocalRuns = useGameStore((state) => state.loadLocalRuns);
    const selectLocalRun = useGameStore((state) => state.selectLocalRun);
    const loadLocalTrajectory = useGameStore((state) => state.loadLocalTrajectory);

    // Load data on mount based on mode
    useEffect(() => {
        if (mode === 'mongodb') {
            loadReactions();
        } else {
            loadLocalRuns();
        }
    }, [mode, loadReactions, loadLocalRuns]);

    const [isSubmitModalOpen, setIsSubmitModalOpen] = useState(false);

    // Ref for auto-scrolling to selected run
    const selectedRunRef = useRef<HTMLButtonElement>(null);
    useEffect(() => {
        if (selectedRunRef.current) {
            selectedRunRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
        }
    }, [selectedLocalRun]);

    // Progress stats for local mode
    const labeledCount = localRuns.filter(r => r.labeled).length;
    const totalCount = localRuns.length;

    return (
        <>
            <SubmitModal
                isOpen={isSubmitModalOpen}
                onClose={() => setIsSubmitModalOpen(false)}
            />
            <div className="absolute top-0 right-0 h-full w-80 bg-gray-900/90 backdrop-blur-md border-l border-gray-700 p-6 overflow-y-auto flex flex-col gap-6">
                {/* Mode Toggle */}
                <div>
                    <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-3">
                        Data Source
                    </h3>
                    <div className="flex rounded overflow-hidden border border-gray-700 mb-4">
                        <button
                            onClick={() => setMode('local')}
                            className={`flex-1 py-2 px-3 text-xs font-bold transition-colors ${mode === 'local'
                                ? 'bg-blue-600 text-white'
                                : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
                                }`}
                        >
                            Local Folder
                        </button>
                        <button
                            onClick={() => setMode('mongodb')}
                            className={`flex-1 py-2 px-3 text-xs font-bold transition-colors ${mode === 'mongodb'
                                ? 'bg-blue-600 text-white'
                                : 'bg-gray-800 text-gray-400 hover:bg-gray-700'
                                }`}
                        >
                            MongoDB
                        </button>
                    </div>

                    {/* --- Local Folder Mode --- */}
                    {mode === 'local' && (
                        <div className="space-y-3">
                            {/* Progress bar */}
                            {totalCount > 0 && (
                                <div>
                                    <div className="flex justify-between text-xs text-gray-400 mb-1">
                                        <span>Progress</span>
                                        <span className="font-mono">{labeledCount}/{totalCount}</span>
                                    </div>
                                    <div className="w-full bg-gray-800 rounded-full h-2">
                                        <div
                                            className="bg-green-500 h-2 rounded-full transition-all"
                                            style={{ width: `${(labeledCount / totalCount) * 100}%` }}
                                        />
                                    </div>
                                </div>
                            )}

                            {/* Run list */}
                            {isLoadingLocalRuns ? (
                                <div className="text-sm text-gray-500 italic py-4 text-center">Loading runs...</div>
                            ) : localRuns.length === 0 ? (
                                <div className="text-sm text-gray-500 italic py-4 text-center">
                                    No runs found. Check LOCAL_RUNS_DIR config.
                                </div>
                            ) : (
                                <div className="max-h-48 overflow-y-auto space-y-1 pr-1">
                                    {localRuns.map((run) => (
                                        <button
                                            key={run.run_dir}
                                            ref={selectedLocalRun?.run_dir === run.run_dir ? selectedRunRef : undefined}
                                            onClick={() => selectLocalRun(run)}
                                            className={`w-full text-left px-3 py-2 rounded text-xs transition-colors flex items-center gap-2 ${selectedLocalRun?.run_dir === run.run_dir
                                                    ? 'bg-blue-600/30 border border-blue-500/50 text-white'
                                                    : run.labeled
                                                        ? 'bg-gray-800/30 border border-gray-700/50 text-gray-500'
                                                        : 'bg-gray-800/50 border border-gray-700/50 text-gray-300 hover:bg-gray-700/50'
                                                }`}
                                        >
                                            {run.labeled ? (
                                                <CheckCircle size={12} className="text-green-400 flex-shrink-0" />
                                            ) : (
                                                <div className="w-3 h-3 rounded-full border border-gray-600 flex-shrink-0" />
                                            )}
                                            <span className="truncate font-mono">{run.run_dir}</span>
                                            {run.n_parser_reactions > 0 && (
                                                <span className="ml-auto text-[10px] bg-yellow-900/30 text-yellow-300 px-1.5 py-0.5 rounded flex-shrink-0">
                                                    {run.n_parser_reactions}r
                                                </span>
                                            )}
                                        </button>
                                    ))}
                                </div>
                            )}

                            {/* Load button */}
                            <button
                                onClick={loadLocalTrajectory}
                                disabled={!selectedLocalRun || isLoadingTrajectory}
                                className={`w-full py-2 px-4 rounded font-bold transition-all ${selectedLocalRun && !isLoadingTrajectory
                                    ? 'bg-blue-600 hover:bg-blue-500 text-white shadow-lg shadow-blue-900/20'
                                    : 'bg-gray-700 text-gray-500 cursor-not-allowed'
                                    }`}
                            >
                                {isLoadingTrajectory ? 'Loading Trajectory...' : 'Load Trajectory'}
                            </button>
                        </div>
                    )}

                    {/* --- MongoDB Mode --- */}
                    {mode === 'mongodb' && (
                        <div className="space-y-3">
                            <select
                                className="w-full bg-gray-800 border border-gray-700 rounded p-2 text-sm text-white focus:border-blue-500 outline-none"
                                value={selectedReaction?.smiles || ''}
                                onChange={(e) => {
                                    const smiles = e.target.value;
                                    const reaction = availableReactions.find(r => r.smiles === smiles);
                                    if (reaction) {
                                        selectReaction(reaction);
                                    }
                                }}
                                disabled={isLoadingReactions || isLoadingTrajectory}
                            >
                                <option value="" disabled>
                                    {isLoadingReactions ? 'Loading reactions...' : 'Select a reaction'}
                                </option>
                                {availableReactions.map((reaction) => (
                                    <option key={reaction.smiles} value={reaction.smiles}>
                                        {reaction.smiles} ({reaction.count} trajectories)
                                    </option>
                                ))}
                            </select>

                            <button
                                onClick={loadTrajectoryFromBackend}
                                disabled={!selectedReaction || isLoadingTrajectory}
                                className={`w-full py-2 px-4 rounded font-bold transition-all ${selectedReaction && !isLoadingTrajectory
                                    ? 'bg-blue-600 hover:bg-blue-500 text-white shadow-lg shadow-blue-900/20'
                                    : 'bg-gray-700 text-gray-500 cursor-not-allowed'
                                    }`}
                            >
                                {isLoadingTrajectory ? 'Loading Trajectory...' : 'Load Trajectory'}
                            </button>
                        </div>
                    )}

                    {/* Mock data + error (always available) */}
                    <div className="space-y-3 mt-3">
                        <button
                            onClick={useMockData}
                            disabled={isLoadingTrajectory}
                            className={`w-full py-2 px-4 rounded font-bold transition-all ${!isLoadingTrajectory
                                ? 'bg-purple-600 hover:bg-purple-500 text-white shadow-lg shadow-purple-900/20'
                                : 'bg-gray-700 text-gray-500 cursor-not-allowed'
                                }`}
                        >
                            Use Mock Data
                        </button>

                        {backendError && (
                            <div className="bg-red-900/20 border border-red-700/50 p-3 rounded text-sm text-red-200">
                                Error: {backendError}
                            </div>
                        )}
                    </div>
                </div>

                <div>
                    <h2 className="text-xl font-bold text-white mb-2">Score</h2>
                    <div className="text-4xl font-mono text-green-400">{score}</div>
                </div>

                <div>
                    <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-2">
                        Visual Settings
                    </h3>
                    <button
                        onClick={toggleAtomVisibility}
                        className={`w-full py-2 px-3 rounded text-sm font-medium transition-colors ${areAtomsVisible
                            ? 'bg-blue-600 hover:bg-blue-500 text-white'
                            : 'bg-gray-700 hover:bg-gray-600 text-gray-300'
                            }`}
                    >
                        {areAtomsVisible ? 'Hide Atoms' : 'Show Atoms'}
                    </button>
                </div>

                <div>
                    <div>
                        <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider mb-4">
                            Labeling Controls
                        </h3>

                        <div className="space-y-4">
                            {/* Selection Info */}
                            <div className="bg-gray-800/50 p-3 rounded border border-gray-700">
                                <div className="flex justify-between items-center mb-1">
                                    <div className="text-xs text-gray-400">Selected Atoms</div>
                                    <div className="text-xs font-bold text-blue-400">{labelingStage}</div>
                                </div>
                                {selectedAtoms.length === 0 ? (
                                    <div className="text-gray-500 text-sm italic">None selected</div>
                                ) : (
                                    <div className="flex flex-wrap gap-1">
                                        {selectedAtoms.map(id => (
                                            <span key={id} className="px-2 py-1 bg-blue-900/50 text-blue-200 text-xs rounded">
                                                ID: {id}
                                            </span>
                                        ))}
                                    </div>
                                )}
                            </div>

                            {labelingStage === 'SELECTION' && (
                                <button
                                    onClick={startLabeling}
                                    disabled={selectedAtoms.length < 2}
                                    className={`w-full py-3 px-4 rounded font-bold transition-all ${selectedAtoms.length >= 2
                                        ? 'bg-blue-600 hover:bg-blue-500 text-white shadow-lg shadow-blue-900/20'
                                        : 'bg-gray-700 text-gray-500 cursor-not-allowed'
                                        }`}
                                >
                                    Start Labeling
                                </button>
                            )}

                            {labelingStage === 'REACTANT' && (
                                <div className="space-y-3 animate-in fade-in slide-in-from-bottom-4">
                                    <div className="bg-yellow-900/20 border border-yellow-700/50 p-3 rounded text-sm text-yellow-200">
                                        <p className="font-bold mb-1">Step 1: Define Reactants</p>
                                        <p className="text-xs opacity-80">
                                            1. Scrub to the <strong>Start Frame</strong>.
                                            <br />
                                            2. Click atom pairs to toggle bonds.
                                        </p>
                                    </div>

                                    <button
                                        onClick={confirmReactants}
                                        className="w-full py-3 px-4 rounded font-bold bg-blue-600 hover:bg-blue-500 text-white shadow-lg transition-all"
                                    >
                                        Next: Define Products
                                    </button>

                                    <button
                                        onClick={cancelLabeling}
                                        className="w-full py-2 px-4 rounded text-sm text-gray-400 hover:text-white hover:bg-gray-800 transition-all"
                                    >
                                        Cancel
                                    </button>
                                </div>
                            )}

                            {labelingStage === 'PRODUCT' && (
                                <div className="space-y-3 animate-in fade-in slide-in-from-bottom-4">
                                    <div className="bg-green-900/20 border border-green-700/50 p-3 rounded text-sm text-green-200">
                                        <p className="font-bold mb-1">Step 2: Define Products</p>
                                        <p className="text-xs opacity-80">
                                            1. Scrub to the <strong>End Frame</strong>.
                                            <br />
                                            2. Click atom pairs to toggle bonds.
                                        </p>
                                    </div>

                                    <div>
                                        <label className="text-xs text-gray-400 block mb-1">Comment</label>
                                        <textarea
                                            value={labelingComment}
                                            onChange={(e) => setLabelingComment(e.target.value)}
                                            className="w-full bg-gray-800 border border-gray-700 rounded p-2 text-sm text-white focus:border-blue-500 outline-none resize-none h-20"
                                            placeholder="Describe the reaction..."
                                        />
                                    </div>

                                    <button
                                        onClick={commitReaction}
                                        className="w-full py-3 px-4 rounded font-bold bg-green-600 hover:bg-green-500 text-white shadow-lg shadow-green-900/20 transition-all"
                                    >
                                        Commit Reaction
                                    </button>

                                    <button
                                        onClick={cancelLabeling}
                                        className="w-full py-2 px-4 rounded text-sm text-gray-400 hover:text-white hover:bg-gray-800 transition-all"
                                    >
                                        Cancel
                                    </button>
                                </div>
                            )}
                        </div>
                    </div>
                </div>

                <div className="flex-1 overflow-hidden flex flex-col">
                    <div className="flex justify-between items-center mb-4">
                        <h3 className="text-sm font-semibold text-gray-400 uppercase tracking-wider">
                            Detected Reactions
                        </h3>
                        <div className="flex gap-2">
                            <button
                                onClick={() => {
                                    const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify({
                                        trajectory_mongo_id: "mock_id_123",
                                        reactions: detectedReactions
                                    }, null, 2));
                                    const downloadAnchorNode = document.createElement('a');
                                    downloadAnchorNode.setAttribute("href", dataStr);
                                    downloadAnchorNode.setAttribute("download", "reactions.json");
                                    document.body.appendChild(downloadAnchorNode);
                                    downloadAnchorNode.click();
                                    downloadAnchorNode.remove();
                                }}
                                className="text-xs bg-blue-900/50 hover:bg-blue-800 text-blue-200 px-2 py-1 rounded transition-colors"
                            >
                                Export JSON
                            </button>
                            <button
                                onClick={() => setIsSubmitModalOpen(true)}
                                disabled={mode === 'mongodb' && detectedReactions.length === 0}
                                className={`text-xs px-2 py-1 rounded transition-colors font-bold ${(mode === 'local' || detectedReactions.length > 0)
                                        ? 'bg-green-600 hover:bg-green-500 text-white'
                                        : 'bg-gray-700 text-gray-500 cursor-not-allowed'
                                    }`}
                            >
                                Finish Trajectory
                            </button>
                        </div>
                    </div>

                    <div className="overflow-y-auto space-y-3 pr-2">
                        {detectedReactions.length === 0 ? (
                            <div className="text-gray-600 text-sm">No reactions detected yet.</div>
                        ) : (
                            detectedReactions.map((reaction, idx) => (
                                <div key={idx} className="bg-gray-800/50 p-3 rounded border border-gray-700 text-sm">
                                    <div className="flex items-center gap-2 text-green-400 mb-1">
                                        <CheckCircle size={14} />
                                        <span className="font-bold">Reaction #{idx + 1}</span>
                                    </div>
                                    <div className="grid grid-cols-2 gap-x-2 gap-y-1 text-xs text-gray-400 mt-2">
                                        <span>Start: {reaction.start_idx}</span>
                                        <span>End: {reaction.end_idx}</span>
                                        <span className="col-span-2">Atoms: {reaction.participants.join(', ')}</span>

                                        <div className="col-span-2 mt-2 bg-black/20 p-2 rounded">
                                            <div className="font-mono text-[10px] text-gray-500 mb-1">Connectivity</div>
                                            <div className="grid grid-cols-2 gap-2">
                                                <div>
                                                    <span className="block text-[10px] uppercase text-gray-600">Reactant</span>
                                                    <span className="font-mono text-gray-300">
                                                        [{reaction.reactant_connectivity.map(p => `[${p.join(',')}]`).join(', ')}]
                                                    </span>
                                                </div>
                                                <div>
                                                    <span className="block text-[10px] uppercase text-gray-600">Product</span>
                                                    <span className="font-mono text-gray-300">
                                                        [{reaction.product_connectivity.map(p => `[${p.join(',')}]`).join(', ')}]
                                                    </span>
                                                </div>
                                            </div>
                                        </div>
                                    </div>
                                    {reaction.comments && (
                                        <div className="mt-2 text-xs text-gray-300 italic border-t border-gray-700 pt-2">
                                            "{reaction.comments}"
                                        </div>
                                    )}
                                </div>
                            ))
                        )}
                    </div>
                </div>
            </div>
        </>
    );
};
