import type { FreeChoice } from "../types";

// SPEC F5: state the airline's own rule and link to it. Never claim compensation,
// so the text is whatever the API returned and nothing is added to it.
export default function FreeChoiceBanner({ freeChoice }: { freeChoice: FreeChoice }) {
  return (
    <section className="rounded-lg border border-blue-700 bg-blue-50 px-4 py-3">
      <p className="text-base text-neutral-900">{freeChoice.rule}</p>
      {freeChoice.url && (
        <a
          className="mt-1 inline-block text-base font-medium text-blue-900 underline"
          href={freeChoice.url}
          target="_blank"
          rel="noreferrer"
        >
          {freeChoice.airline} refund and rebooking policy
        </a>
      )}
    </section>
  );
}
