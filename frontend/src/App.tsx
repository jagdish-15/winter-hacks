import { Route, Routes } from "react-router-dom";

import Check from "./routes/Check";
import Proof from "./routes/Proof";
import Replay from "./routes/Replay";
import Verdict from "./routes/Verdict";

export default function App() {
  return (
    <div className="min-h-screen bg-white text-neutral-900 flex flex-col">
      <main className="flex-1 w-full max-w-2xl mx-auto px-4 py-6">
        <Routes>
          <Route path="/" element={<Check />} />
          <Route path="/verdict" element={<Verdict />} />
          <Route path="/replay/:date" element={<Replay />} />
          <Route path="/proof" element={<Proof />} />
        </Routes>
      </main>
      <footer className="w-full max-w-2xl mx-auto px-4 py-6 text-sm text-neutral-600">
        Decision support, not a guarantee. Weather and backlog only; crew or aircraft issues are
        not modelled.
      </footer>
    </div>
  );
}
