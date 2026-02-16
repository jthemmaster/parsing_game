import React from 'react';
import { useGameStore } from '../../store/gameStore';

interface SubmitModalProps {
    isOpen: boolean;
    onClose: () => void;
}

export const SubmitModal: React.FC<SubmitModalProps> = ({ isOpen, onClose }) => {
    const detectedReactions = useGameStore((state) => state.detectedReactions);
    const submitLabels = useGameStore((state) => state.submitLabels);
    const submitLocalLabelsAction = useGameStore((state) => state.submitLocalLabels);
    const isSubmitting = useGameStore((state) => state.isSubmitting);
    const backendError = useGameStore((state) => state.backendError);
    const selectedReaction = useGameStore((state) => state.selectedReaction);
    const mode = useGameStore((state) => state.mode);
    const selectedLocalRun = useGameStore((state) => state.selectedLocalRun);

    if (!isOpen) return null;

    const isLocal = mode === 'local';

    const handleSubmit = async () => {
        try {
            if (isLocal) {
                await submitLocalLabelsAction();
            } else {
                await submitLabels();
            }
            onClose();
            alert(isLocal
                ? `Saved to labeled_reactions.json (${detectedReactions.length} reactions)`
                : 'Successfully saved to parsing_dataset!'
            );
        } catch (e) {
            // Error is handled in store and displayed below
        }
    };

    // In local mode, zero-reaction submissions are valid (= "no reaction" ground truth)
    const canSubmit = isLocal
        ? !isSubmitting && selectedLocalRun !== null
        : !isSubmitting && detectedReactions.length > 0;

    return (
        <div style={{
            position: 'fixed',
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            backgroundColor: 'rgba(0,0,0,0.8)',
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            zIndex: 1000,
            color: 'white',
            fontFamily: 'Inter, sans-serif'
        }}>
            <div style={{
                backgroundColor: '#1E1E1E',
                padding: '2rem',
                borderRadius: '12px',
                width: '500px',
                maxWidth: '90%',
                border: '1px solid #333'
            }}>
                <h2 style={{ marginTop: 0, marginBottom: '1rem' }}>Review & Submit</h2>

                <div style={{ marginBottom: '1.5rem', color: '#AAA' }}>
                    {isLocal ? (
                        <p>Run: <span style={{ fontFamily: 'monospace' }}>{selectedLocalRun?.run_dir || '—'}</span></p>
                    ) : (
                        <>
                            <p>Source: {selectedReaction?.source_collection}</p>
                            <p>Trajectory ID: {selectedReaction?.example_trajectory_id}</p>
                        </>
                    )}
                </div>

                <div style={{
                    maxHeight: '300px',
                    overflowY: 'auto',
                    marginBottom: '1.5rem',
                    backgroundColor: '#252525',
                    padding: '1rem',
                    borderRadius: '8px'
                }}>
                    <h3 style={{ marginTop: 0, fontSize: '1rem' }}>Identified Reactions ({detectedReactions.length})</h3>
                    {detectedReactions.length === 0 ? (
                        <p style={{ color: '#888', fontStyle: 'italic' }}>
                            {isLocal
                                ? 'No reactions — this will be saved as "no reaction" ground truth.'
                                : 'No reactions identified yet.'}
                        </p>
                    ) : (
                        <ul style={{ paddingLeft: '1.2rem' }}>
                            {detectedReactions.map((r, idx) => (
                                <li key={idx} style={{ marginBottom: '0.5rem' }}>
                                    <span style={{ color: '#4CAF50', fontWeight: 'bold' }}>
                                        {r.start_idx} - {r.end_idx}
                                    </span>
                                    : {r.comments || "No comments"}
                                </li>
                            ))}
                        </ul>
                    )}
                </div>

                {backendError && (
                    <div style={{
                        color: '#FF5252',
                        marginBottom: '1rem',
                        padding: '0.5rem',
                        backgroundColor: 'rgba(255, 82, 82, 0.1)',
                        borderRadius: '4px'
                    }}>
                        Error: {backendError}
                    </div>
                )}

                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '1rem' }}>
                    <button
                        onClick={onClose}
                        disabled={isSubmitting}
                        style={{
                            padding: '0.6rem 1.2rem',
                            backgroundColor: 'transparent',
                            border: '1px solid #555',
                            color: '#EEE',
                            borderRadius: '6px',
                            cursor: 'pointer'
                        }}
                    >
                        Cancel
                    </button>
                    <button
                        onClick={handleSubmit}
                        disabled={!canSubmit}
                        style={{
                            padding: '0.6rem 1.2rem',
                            backgroundColor: !canSubmit ? '#555' : '#4CAF50',
                            border: 'none',
                            color: 'white',
                            borderRadius: '6px',
                            cursor: !canSubmit ? 'not-allowed' : 'pointer',
                            fontWeight: 'bold'
                        }}
                    >
                        {isSubmitting ? 'Submitting...' : isLocal ? 'Save to File' : 'Commit to Database'}
                    </button>
                </div>
            </div>
        </div>
    );
};
