import { phoneParts, spokenNumber } from "./phone";

/** Road paint: heavy, stretched and foreshortened, the way SLOW is painted for drivers. */
export function Painted({ number }: { number: string }) {
  const lines = number ? phoneParts(number) : ["LOOK"];
  const paint = (
    <span className="paint" aria-hidden="true">
      {lines.map((line) => (
        <span key={line}>{line}</span>
      ))}
    </span>
  );
  if (!number) return paint;
  return (
    <a className="number" href={`tel:${number}`} data-demo="phone-number">
      <span className="hidden">Call Ruth on {spokenNumber(number)}</span>
      {paint}
    </a>
  );
}
