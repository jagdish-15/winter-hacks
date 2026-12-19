import { useEffect, useState } from "react";

import { getProof } from "../api";
import type { ProofResponse } from "../types";

// B5 builds F7 here: calibration chart, benchmark table, method and limits.
export default function Proof() {
  const [proof, setProof] = useState<ProofResponse | null>(null);

  useEffect(() => {
    let live = true;
    getProof().then((result) => {
      if (live) setProof(result);
    });
    return () => {
      live = false;
    };
  }, []);

  if (!proof) return <p>Loading proof…</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold mb-2">Track record</h1>
      <p className="text-neutral-700">
        {proof.n_mornings} mornings across {proof.winters.join(", ")}.
      </p>
      <p className="text-sm text-neutral-600 mt-4">{proof.ground_truth_source}</p>
    </div>
  );
}
