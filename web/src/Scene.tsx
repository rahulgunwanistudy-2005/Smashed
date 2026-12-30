/**
 * The street from above, the way an officer sketches it. Only what is known is drawn solid:
 * the parked car, the shop, the marks on the road. The van is a dashed outline, because
 * working out what it was is the caller's job.
 */
export function Scene() {
  return (
    <svg className="scene" viewBox="0 0 560 700" preserveAspectRatio="xMaxYMid meet" role="img" aria-label="Plan of Mill Street: a parked car, tire marks beside it, and the outline of a van.">
      <path className="tyre" d="M236 700C240 590 300 520 312 440S300 290 312 206 352 80 356 0" />
      <path className="tyre" d="M308 700C312 590 372 530 384 446S372 294 384 210 424 84 428 0" />

      <g className="van" transform="translate(286 236) rotate(3)">
        <rect x="0" y="0" width="118" height="256" rx="14" />
        <path d="M10 52h98" />
      </g>
      <text className="label" x="318" y="376">A van</text>

      <g className="car" transform="translate(452 330)">
        <rect className="body" x="0" y="0" width="96" height="206" rx="26" />
        <path className="window" d="M14 62q34-22 68 0l-6 28H20z" />
        <path className="window" d="M18 158h60l5 20q-35 13-70 0z" />
        <path className="line" d="M0 80h-9v14h9M96 80h9v14h-9M48 8v34M48 186v14" />
      </g>

      <g className="measure">
        <path d="M400 566h52M400 556v20M452 556v20" />
        <text x="392" y="602">3 ft 1 in</text>
      </g>
    </svg>
  );
}
