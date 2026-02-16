import { useEffect } from 'react';
import { Play, Pause } from 'lucide-react';
import { useGameStore } from '../../store/gameStore';

export const Timeline = () => {
    const currentFrame = useGameStore((state) => state.currentFrame);
    const trajectory = useGameStore((state) => state.trajectory);
    const isPlaying = useGameStore((state) => state.isPlaying);
    const setFrame = useGameStore((state) => state.setFrame);
    const togglePlay = useGameStore((state) => state.togglePlay);
    const nextFrame = useGameStore((state) => state.nextFrame);

    const totalFrames = trajectory.length;

    useEffect(() => {
        let interval: number;
        if (isPlaying) {
            interval = setInterval(() => {
                nextFrame();
            }, 50) as unknown as number;
        }
        return () => clearInterval(interval);
    }, [isPlaying, nextFrame]);

    return (
        <div className="absolute bottom-0 left-0 w-full bg-gray-900/80 backdrop-blur-md p-4 border-t border-gray-700">
            <div className="flex items-center gap-4 max-w-4xl mx-auto">
                <button
                    onClick={togglePlay}
                    className="p-2 rounded-full bg-blue-600 hover:bg-blue-500 transition-colors"
                >
                    {isPlaying ? <Pause size={20} /> : <Play size={20} />}
                </button>

                <div className="flex-1 flex flex-col gap-1">
                    <div className="flex justify-between text-xs text-gray-400 font-mono">
                        <span>Frame: {currentFrame}</span>
                        <span>{totalFrames}</span>
                    </div>
                    <input
                        type="range"
                        min={0}
                        max={totalFrames - 1}
                        value={currentFrame}
                        onChange={(e) => setFrame(parseInt(e.target.value))}
                        className="w-full h-2 bg-gray-700 rounded-lg appearance-none cursor-pointer accent-blue-500"
                    />
                </div>
            </div>
        </div>
    );
};
