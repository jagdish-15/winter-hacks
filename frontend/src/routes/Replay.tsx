import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";

import { getReplay } from "../api";
import type { ReplayResponse } from "../types";

// B5 builds F6 here: slider, arrow-key stepping, the three columns and the charts.
export default function Replay() {
  const { date } = useParams<{ date: string }>();
  const [replay, setReplay] = useState<ReplayResponse | null>(null);

  useEffect(() => {
    if (!date) return;
    let live = true;
    getReplay(date).then((result) => {
      if (live) setReplay(result);
    });
    return () => {
      live = false;
    };
  }, [date]);

  if (!replay) return <p>Loading replay…</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-2">Replay {replay.date}</h1>
      <p className="text-neutral-700">{replay.steps.length} steps loaded.</p>
    </div>
  );
}
