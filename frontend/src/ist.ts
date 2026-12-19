// Everything in this product happens at VIDP, so all times are IST. We slice the
// strings rather than going through Date, so a judge in another timezone sees
// exactly the same values as we do — SPEC §9 requires determinism.

export const IST_OFFSET = "+05:30";

/** "2025-12-30T06:00+05:30" -> "2025-12-30T06:00" for a datetime-local input. */
export function toInputValue(iso: string): string {
  return iso.slice(0, 16);
}

/** "2025-12-30T06:00" from a datetime-local input -> "2025-12-30T06:00+05:30". */
export function toIst(inputValue: string): string {
  return inputValue ? `${inputValue.slice(0, 16)}${IST_OFFSET}` : "";
}

/** "2025-12-30T06:00+05:30" -> "06:00". */
export function hhmm(iso: string): string {
  return iso.slice(11, 16);
}
