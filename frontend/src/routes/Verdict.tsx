import { useEffect, useState } from "react";
import { Link, useLocation, useSearchParams } from "react-router-dom";

import { VERDICT_STATES, postVerdict } from "../api";
import FreeChoiceBanner from "../components/FreeChoiceBanner";
import FreshnessStamp from "../components/FreshnessStamp";
import OddsStrip from "../components/OddsStrip";
import VerdictCard from "../components/VerdictCard";
import { IST_OFFSET } from "../ist";
import { PRIYA } from "../presets";
import type { VerdictRequest, VerdictResponse } from "../types";

/** `?t=09:00` freezes the clock on the request's own date (SPEC §9). */
function atTime(request: VerdictRequest, t: string | null): VerdictRequest {
  if (!t) return request;
  return { ...request, now: `${request.scheduled_dep.slice(0, 10)}T${t}${IST_OFFSET}` };
}

export default function Verdict() {
  const location = useLocation();
  const [params] = useSearchParams();
  const [response, setResponse] = useState<VerdictResponse | null>(null);

  const forced = params.get("fixture");
  const forcedResponse = forced ? VERDICT_STATES[forced] : undefined;

  const fromForm = (location.state as { request?: VerdictRequest } | null)?.request;
  const base = fromForm ?? (params.get("preset") === "priya" ? PRIYA : null);
  const request = base ? atTime(base, params.get("t")) : null;

  useEffect(() => {
    if (forcedResponse || !request) return;
    let live = true;
    postVerdict(request).then((result) => {
      if (live) setResponse(result);
    });
    return () => {
      live = false;
    };
    // The request is rebuilt each render, so key the effect on its content.
  }, [JSON.stringify(request), forcedResponse]);

  const shown = forcedResponse ?? response;

  if (!forcedResponse && !request) {
    return (
      <div>
        <p className="mb-4 text-lg">No flight details yet.</p>
        <Link className="text-lg underline" to="/">
          Start from the check form
        </Link>
      </div>
    );
  }

  if (!shown) {
    return <p className="text-lg">Working it out…</p>;
  }

  return (
    <div className="space-y-4">
      <VerdictCard response={shown} />
      <OddsStrip response={shown} />
      {shown.free_choice.active && <FreeChoiceBanner freeChoice={shown.free_choice} />}
      <FreshnessStamp conditions={shown.conditions} />

      <div className="flex items-center justify-between pt-2">
        <Link className="text-base underline" to="/">
          Check another flight
        </Link>
        <Link className="text-base underline" to="/proof">
          How accurate is this?
        </Link>
      </div>

      {forced && (
        <p data-dev-badge className="text-xs text-neutral-500">
          fixture: {forced}
        </p>
      )}
    </div>
  );
}
