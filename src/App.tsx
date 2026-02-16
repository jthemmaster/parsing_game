import { Scene } from './components/Scene';
import { Timeline } from './components/UI/Timeline';
import { Overlay } from './components/UI/Overlay';

function App() {
  return (
    <div className="w-full h-screen bg-black text-white flex flex-col overflow-hidden">
      <div className="flex-1 relative">
        <Scene />
        <Overlay />
        <Timeline />
      </div>
    </div>
  );
}

export default App;
