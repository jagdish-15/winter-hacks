import { useEffect, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";

import { postVerdict } from "../api";
import { PRIYA } from "../presets";
import type { VerdictRequest, VerdictResponse } from "../types";

// B4 turns this into the real verdict card (F2-F5). For now it just proves the
// request round-trips and renders whatever the API or the fixture returns.
export default function Verdict() {
  const location = useLocation();
  const [params] = useSearchParams();
  const [response, setResponse] = useState<VerdictResponse | null>(null);

  const fromForm = (location.state as { request?: VerdictRequest } | null)?.request;
  const request = fromForm ?? (params.get("preset") === "priya" ? PRIYA : null);

  useEffect(() => {
    if (!request) return;
    let live = true;
    postVerdict(request).then((result) => {
      if (live) setResponse(result);
    });
    return () => {
      live = false;
    };
    // The request object is rebuilt each render, so key the effect on its content.
  }, [JSON.stringify(request)]);

  if (!request) {
    return (
      <div>
        <p className="mb-4">No flight details yet.</p>
        <Link className="underline" to="/">
          Start from the check form
        </Link>
      </div>
    );
  }

  if (!response) {
    return <p>Working it out…</p>;
  }

  return (
    <div className="space-y-4">
      <p className="text-4xl font-bold">{response.verdict.replace("_", " ")}</p>
      <p className="text-lg">{response.why}</p>
      <p>
        {Math.round(response.p_in_time * 100)}% · based on {response.n_mornings} similar mornings
        {response.low_confidence ? " · low confidence" : ""}
      </p>
      <p className="text-sm text-neutral-600">
        Latest observation {response.conditions.obs_time} · {response.conditions.vis_m} m ·{" "}
        {response.conditions.age_min} min ago{response.conditions.stale ? " · stale" : ""}
      </p>
      <Link className="underline" to="/">
        Check another flight
      </Link>
    </div>
  );
}
