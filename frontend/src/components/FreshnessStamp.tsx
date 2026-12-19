import { hhmm } from "../ist";
import type { ConditionsSummary } from "../types";

export default function FreshnessStamp({ conditions }: { conditions: ConditionsSummary }) {
  // SPEC F4: amber once the observation is over an hour old.
  const old = conditions.stale || conditions.age_min > 60;
  const tone = old
    ? "border-amber-700 bg-amber-50 text-amber-900"
    : "border-neutral-300 text-neutral-700";

  return (
    <section className={`rounded-lg border px-4 py-3 text-sm ${tone}`}>
      Latest VIDP observation: {conditions.vis_m ?? "—"} m visibility at {hhmm(conditions.obs_time)}
      , {conditions.age_min} min ago{old ? " — this reading is stale" : ""}.
    </section>
  );
}
