import requestPriya from "@contracts/fixtures/request_priya.json";

import type { VerdictRequest } from "./types";

export const PRIYA = requestPriya as unknown as VerdictRequest;

export const EMPTY_REQUEST: VerdictRequest = {
  airline: "IndiGo",
  scheduled_dep: "",
  current_new_time: "",
  mode: "fallback",
  deadline: null,
  flight_duration_min: 135,
  fallback: { type: "train", dep: "", arr: "", minutes_to_reach: 45 },
  bags_checked: false,
};
