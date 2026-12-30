import { type ReactNode, useLayoutEffect, useRef, useState } from "react";

/**
 * The solid yellow line, painted from the false word down to the question that caused it.
 * It leaves the word, runs down the gutter beside the text, and turns in under the quote.
 */
export function PaintedLine({
  from,
  to,
  show,
  children,
}: {
  from: string;
  to: string;
  show: boolean;
  children: ReactNode;
}) {
  const box = useRef<HTMLDivElement>(null);
  const line = useRef<SVGPathElement>(null);
  const [path, setPath] = useState("");

  useLayoutEffect(() => {
    const area = box.current;
    if (!show || !area) return setPath("");
    const measure = () => setPath(route(area, from, to));
    measure();
    const watcher = new ResizeObserver(measure);
    watcher.observe(area);
    void document.fonts.ready.then(measure);
    return () => watcher.disconnect();
  }, [from, to, show]);

  useLayoutEffect(() => {
    const drawn = line.current;
    drawn?.style.setProperty("--length", `${Math.ceil(drawn.getTotalLength())}px`);
  }, [path]);

  return (
    <div className="painted-area" ref={box}>
      {children}
      {path && (
        <svg className="painted-line" aria-hidden="true">
          <path key={from} ref={line} d={path} />
        </svg>
      )}
    </div>
  );
}

function route(area: HTMLElement, from: string, to: string): string {
  const start = document.getElementById(from)?.getClientRects();
  const finish = document.getElementById(to)?.getClientRects();
  const word = start?.[start.length - 1];
  const quote = finish?.[finish.length - 1];
  if (!word || !quote) return "";
  const origin = area.getBoundingClientRect();
  const half = 5;
  const turn = 18;

  const y1 = word.bottom - origin.top + half - 1;
  const y2 = quote.bottom - origin.top + half + 4;
  const xWord = word.right - origin.left - half;
  const xQuote = quote.left - origin.left;
  // Beside the text on a wide road, down the edge on a narrow one
  const gutter = origin.width - half;
  return [
    `M${word.left - origin.left} ${y1}`,
    `H${xWord}`,
    `H${gutter - turn}`,
    `Q${gutter} ${y1} ${gutter} ${y1 + turn}`,
    `V${y2 - turn}`,
    `Q${gutter} ${y2} ${gutter - turn} ${y2}`,
    `H${xQuote}`,
  ].join("");
}
