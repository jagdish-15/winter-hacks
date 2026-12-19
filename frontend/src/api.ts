import conditionsFixture from "@contracts/fixtures/conditions.json";
import healthFixture from "@contracts/fixtures/health.json";
import proofFixture from "@contracts/fixtures/proof.json";
import replayFixture from "@contracts/fixtures/replay_demo.json";
import verdictLeaveFixture from "@contracts/fixtures/verdict_leave.json";
import verdictLowconfFixture from "@contracts/fixtures/verdict_lowconf_stale.json";
import verdictFixture from "@contracts/fixtures/verdict_priya.json";
import verdictWaitFixture from "@contracts/fixtures/verdict_wait.json";

import type {
  ConditionsResponse,
  HealthResponse,
  ProofResponse,
  ReplayResponse,
  VerdictRequest,
  VerdictResponse,
} from "./types";

const BASE = (import.meta.env.VITE_API_URL ?? "").replace(/\/$/, "");

// The fixtures carry a _placeholder flag the contract types do not model.
export const FIXTURES = {
  conditions: conditionsFixture as unknown as ConditionsResponse,
  health: healthFixture as unknown as HealthResponse,
  proof: proofFixture as unknown as ProofResponse,
  replay: replayFixture as unknown as ReplayResponse,
  verdict: verdictFixture as unknown as VerdictResponse,
};

// Reachable only through ?fixture=… so every verdict state can be shown on camera.
export const VERDICT_STATES: Record<string, VerdictResponse> = {
  priya: verdictFixture as unknown as VerdictResponse,
  wait: verdictWaitFixture as unknown as VerdictResponse,
  leave: verdictLeaveFixture as unknown as VerdictResponse,
  lowconf: verdictLowconfFixture as unknown as VerdictResponse,
};

async function call<T>(path: string, fallback: T, init?: RequestInit): Promise<T> {
  if (!BASE) {
    console.warn(`[api] VITE_API_URL is empty — serving the bundled fixture for ${path}`);
    return fallback;
  }
  try {
    const response = await fetch(`${BASE}${path}`, init);
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`);
    }
    return (await response.json()) as T;
  } catch (error) {
    console.warn(`[api] ${path} failed (${error}) — serving the bundled fixture`);
    return fallback;
  }
}

export function postVerdict(request: VerdictRequest): Promise<VerdictResponse> {
  return call("/v1/verdict", FIXTURES.verdict, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
  });
}

export function getConditions(): Promise<ConditionsResponse> {
  return call("/v1/conditions", FIXTURES.conditions);
}

export function getReplay(date: string): Promise<ReplayResponse> {
  return call(`/v1/replay/${date}`, FIXTURES.replay);
}

export function getProof(): Promise<ProofResponse> {
  return call("/v1/proof", FIXTURES.proof);
}

export function getHealth(): Promise<HealthResponse> {
  return call("/v1/health", FIXTURES.health);
}
