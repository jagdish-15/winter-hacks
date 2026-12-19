import { Line, LineChart, ResponsiveContainer, YAxis } from "recharts";

import type { VerdictResponse } from "../types";

export default function OddsStrip({ response }: { response: VerdictResponse }) {
  const points = response.curve.map((point) => ({ t: point.t, pct: Math.round(point.p * 100) }));

  return (
    <section className="rounded-lg border border-neutral-300 p-4">
      <div className="flex items-baseline justify-between gap-3">
        <p className="text-3xl font-bold text-neutral-900">
          {Math.round(response.p_in_time * 100)}%
        </p>
        {response.low_confidence && (
          <span className="rounded bg-neutral-200 px-2 py-1 text-xs font-semibold text-neutral-800">
            Low confidence
          </span>
        )}
      </div>
      <p className="mt-1 text-sm text-neutral-700">
        chance you depart in time · based on {response.n_mornings} similar mornings
      </p>

      {points.length > 1 && (
        <div className="mt-3 text-neutral-500" aria-hidden="true">
          <ResponsiveContainer width="100%" height={72}>
            <LineChart data={points} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
              <YAxis hide domain={[0, 100]} />
              {/* Animation off: SPEC §9 wants the same pixels on every take. */}
              <Line
                type="monotone"
                dataKey="pct"
                stroke="currentColor"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
