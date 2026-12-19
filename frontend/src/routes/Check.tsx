import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { toInputValue, toIst } from "../ist";
import { EMPTY_REQUEST, PRIYA } from "../presets";
import { AIRLINES, type Airline, type Mode, type VerdictRequest } from "../types";

interface FormState {
  airline: Airline;
  scheduled_dep: string;
  current_new_time: string;
  mode: Mode;
  deadline: string;
  flight_duration_min: string;
  fallback_type: string;
  fallback_dep: string;
  fallback_arr: string;
  minutes_to_reach: string;
  bags_checked: boolean;
}

function fromRequest(request: VerdictRequest): FormState {
  return {
    airline: request.airline,
    scheduled_dep: toInputValue(request.scheduled_dep),
    current_new_time: toInputValue(request.current_new_time),
    mode: request.mode,
    deadline: request.deadline ? toInputValue(request.deadline) : "",
    flight_duration_min: String(request.flight_duration_min),
    fallback_type: request.fallback?.type ?? "train",
    fallback_dep: request.fallback ? toInputValue(request.fallback.dep) : "",
    fallback_arr: request.fallback ? toInputValue(request.fallback.arr) : "",
    minutes_to_reach: String(request.fallback?.minutes_to_reach ?? 45),
    bags_checked: request.bags_checked,
  };
}

function toRequest(form: FormState, now?: string | null): VerdictRequest {
  return {
    airline: form.airline,
    scheduled_dep: toIst(form.scheduled_dep),
    current_new_time: toIst(form.current_new_time),
    now: now ?? null,
    mode: form.mode,
    deadline: form.mode === "deadline" ? toIst(form.deadline) : null,
    flight_duration_min: Number(form.flight_duration_min) || 135,
    fallback:
      form.mode === "fallback"
        ? {
            type: form.fallback_type,
            dep: toIst(form.fallback_dep),
            arr: toIst(form.fallback_arr),
            minutes_to_reach: Number(form.minutes_to_reach) || 0,
          }
        : null,
    bags_checked: form.bags_checked,
  };
}

const field = "w-full rounded border border-neutral-400 px-3 py-2 text-base";
const labelText = "block text-sm font-medium mb-1";

export default function Check() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [form, setForm] = useState<FormState>(() => fromRequest(EMPTY_REQUEST));

  const preset = params.get("preset");
  useEffect(() => {
    if (preset === "priya") {
      setForm(fromRequest(PRIYA));
    }
  }, [preset]);

  function set<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const request = toRequest(form, preset === "priya" ? PRIYA.now : null);
    navigate("/verdict", { state: { request } });
  }

  return (
    <div>
      <h1 className="text-2xl font-bold mb-1">Ruko Ya Niklo?</h1>
      <p className="text-neutral-700 mb-5">
        Fog at Delhi airport. We tell you whether to wait or leave — not just when.
      </p>

      <button
        type="button"
        onClick={() => setForm(fromRequest(PRIYA))}
        className="mb-5 rounded border border-neutral-900 px-3 py-2 text-sm font-medium"
      >
        Try Priya&apos;s morning
      </button>

      <form onSubmit={submit} className="space-y-4">
        <div>
          <label className={labelText} htmlFor="airline">
            Airline
          </label>
          <select
            id="airline"
            className={field}
            value={form.airline}
            onChange={(e) => set("airline", e.target.value as Airline)}
          >
            {AIRLINES.map((airline) => (
              <option key={airline} value={airline}>
                {airline}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className={labelText} htmlFor="scheduled_dep">
            Scheduled departure
          </label>
          <input
            id="scheduled_dep"
            type="datetime-local"
            required
            className={field}
            value={form.scheduled_dep}
            onChange={(e) => set("scheduled_dep", e.target.value)}
          />
        </div>

        <div>
          <label className={labelText} htmlFor="current_new_time">
            Current &quot;new time&quot; on the board
          </label>
          <input
            id="current_new_time"
            type="datetime-local"
            required
            className={field}
            value={form.current_new_time}
            onChange={(e) => set("current_new_time", e.target.value)}
          />
        </div>

        <fieldset>
          <legend className={labelText}>What are you deciding against?</legend>
          <div className="flex gap-4">
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="mode"
                value="deadline"
                checked={form.mode === "deadline"}
                onChange={() => set("mode", "deadline")}
              />
              <span>I must arrive by</span>
            </label>
            <label className="flex items-center gap-2">
              <input
                type="radio"
                name="mode"
                value="fallback"
                checked={form.mode === "fallback"}
                onChange={() => set("mode", "fallback")}
              />
              <span>I have a backup</span>
            </label>
          </div>
        </fieldset>

        {form.mode === "deadline" ? (
          <div className="space-y-4">
            <div>
              <label className={labelText} htmlFor="deadline">
                Arrive by
              </label>
              <input
                id="deadline"
                type="datetime-local"
                required
                className={field}
                value={form.deadline}
                onChange={(e) => set("deadline", e.target.value)}
              />
            </div>
            <div>
              <label className={labelText} htmlFor="flight_duration_min">
                Flight duration (minutes)
              </label>
              <input
                id="flight_duration_min"
                type="number"
                min="1"
                className={field}
                value={form.flight_duration_min}
                onChange={(e) => set("flight_duration_min", e.target.value)}
              />
            </div>
          </div>
        ) : (
          <div className="space-y-4">
            <div>
              <label className={labelText} htmlFor="fallback_type">
                Backup option
              </label>
              <input
                id="fallback_type"
                type="text"
                className={field}
                placeholder="train, bus, cab…"
                value={form.fallback_type}
                onChange={(e) => set("fallback_type", e.target.value)}
              />
            </div>
            <div>
              <label className={labelText} htmlFor="fallback_dep">
                It departs at
              </label>
              <input
                id="fallback_dep"
                type="datetime-local"
                required
                className={field}
                value={form.fallback_dep}
                onChange={(e) => set("fallback_dep", e.target.value)}
              />
            </div>
            <div>
              <label className={labelText} htmlFor="fallback_arr">
                It arrives at
              </label>
              <input
                id="fallback_arr"
                type="datetime-local"
                required
                className={field}
                value={form.fallback_arr}
                onChange={(e) => set("fallback_arr", e.target.value)}
              />
            </div>
            <div>
              <label className={labelText} htmlFor="minutes_to_reach">
                Minutes to reach it from the airport
              </label>
              <input
                id="minutes_to_reach"
                type="number"
                min="0"
                className={field}
                value={form.minutes_to_reach}
                onChange={(e) => set("minutes_to_reach", e.target.value)}
              />
            </div>
          </div>
        )}

        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={form.bags_checked}
            onChange={(e) => set("bags_checked", e.target.checked)}
          />
          <span>I have checked bags</span>
        </label>

        <button
          type="submit"
          className="w-full rounded bg-neutral-900 px-4 py-3 text-base font-semibold text-white"
        >
          Should I wait?
        </button>
      </form>
    </div>
  );
}
