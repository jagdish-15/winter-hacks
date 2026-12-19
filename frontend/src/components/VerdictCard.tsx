import { hhmm } from "../ist";
import type { VerdictResponse } from "../types";

// SPEC §8: WAIT green, LEAVE red, DECIDE BY amber, everything else neutral.
// Text colours are the 700/800 shades so they clear AA against the tinted panels.
const STYLES: Record<VerdictResponse["verdict"], { word: string; panel: string }> = {
  WAIT: { word: "text-green-800", panel: "border-green-700 bg-green-50" },
  LEAVE: { word: "text-red-800", panel: "border-red-700 bg-red-50" },
  DECIDE_BY: { word: "text-amber-900", panel: "border-amber-700 bg-amber-50" },
};

function label(response: VerdictResponse): string {
  if (response.verdict === "DECIDE_BY") {
    return response.decide_by ? `DECIDE BY ${hhmm(response.decide_by)}` : "DECIDE BY";
  }
  return response.verdict;
}

export default function VerdictCard({ response }: { response: VerdictResponse }) {
  const style = STYLES[response.verdict];
  return (
    <section className={`rykn-slide-in rounded-lg border-2 p-5 ${style.panel}`}>
      {/* text-5xl is 48px, the SPEC §8 floor for the verdict word. */}
      <p className={`text-5xl font-extrabold leading-tight ${style.word}`}>{label(response)}</p>
      {/* text-xl is 20px, clearing the 18px floor for the why line. */}
      <p className="mt-3 text-xl text-neutral-900">{response.why}</p>
    </section>
  );
}
