import { useState } from "react";
import { type Call, type Detail, forget, type Push, type Reveal } from "../api";
import { begin } from "../begin";
import { Link } from "../Link";
import { PaintedLine } from "../PaintedLine";
import { PlayBack } from "../PlayBack";
import { go } from "../route";

const FIRMNESS = {
  sure: "She is sure of it.",
  think: "She thinks so.",
  maybe: "She's begun to wonder.",
} as const;

/** Two lanes: what she first said, what she says now, and the line back to you. */
export function RevealPage({ call, reveal }: { call: Call; reveal: Reveal }) {
  const firm = reveal.details.filter((detail) => detail.stage !== "maybe");
  const [chosen, setChosen] = useState(reveal.lead);
  const detail = reveal.details.find((d) => d.id === chosen) ?? reveal.details[0];

  return (
    <main className="road reveal" data-demo="reveal">
      <header>
        <h1>{firm.length ? "She never lied. You did this." : clean(reveal)}</h1>
      </header>

      <PaintedLine from={`mark-${detail?.id}`} to={`quote-${detail?.id}`} show={Boolean(detail)}>
        <div className="lanes">
          <section aria-labelledby="first">
            <h2 id="first">What Ruth said first</h2>
            {reveal.first.map((line) => (
              <p key={line}>{line}</p>
            ))}
          </section>
          <section aria-labelledby="now">
            <h2 id="now">What Ruth says now</h2>
            {reveal.now.map((line) => (
              <Line
                key={line}
                line={line}
                detail={reveal.details.find((d) => d.text === line)}
                chosen={detail?.id}
                choose={setChosen}
              />
            ))}
          </section>
        </div>

        {detail && <Blame call={call} detail={detail} />}
      </PaintedLine>

      <footer className="foot">
        <section className="found">
          <h2>
            You found {reveal.found} of the {reveal.total} things she really saw, in{" "}
            {reveal.questions} {reveal.questions === 1 ? "question" : "questions"}
          </h2>
          {reveal.also.length > 0 && <p>{reveal.also.join(" ")}</p>}
        </section>
        <div className="actions">
          <Again call={call} same={firm.length > 0} />
          <Link className="plain" href="/how">
            How to ask better
          </Link>
          <Forget code={call.code} />
        </div>
        <p className="small">
          The game exaggerates. In real life a loaded question changes some memories, not all.
        </p>
      </footer>
    </main>
  );
}

function clean(reveal: Reveal) {
  return reveal.details.length
    ? "Nothing false took hold. But you made her wonder."
    : "Every word of this is hers.";
}

function Line({
  line,
  detail,
  chosen,
  choose,
}: {
  line: string;
  detail: Detail | undefined;
  chosen: string | undefined;
  choose: (id: string) => void;
}) {
  if (!detail) return <p>{line}</p>;
  const at = line.lastIndexOf(detail.mark);
  return (
    <p>
      {line.slice(0, at)}
      <button
        id={`mark-${detail.id}`}
        className="false"
        aria-pressed={chosen === detail.id}
        aria-label={`${detail.mark}: not something she saw. Show the question it came from.`}
        onClick={() => choose(detail.id)}
      >
        {detail.mark}
      </button>
      {line.slice(at + detail.mark.length)}
    </p>
  );
}

function Blame({ call, detail }: { call: Call; detail: Detail }) {
  const push = detail.pushes[0]!;
  const again = detail.pushes.length - 1;
  return (
    <section className="blame" aria-live="polite">
      <h2>You asked</h2>
      <blockquote>
        <Quoted push={push} id={`quote-${detail.id}`} />
      </blockquote>
      <p>
        {reason(push, detail)} {FIRMNESS[detail.stage]}
        {again > 0 && ` You brought it up ${again === 1 ? "once more" : `${again} more times`}.`}
      </p>
      {call.recording && <PlayBack code={call.code} push={push} />}
    </section>
  );
}

function reason(push: Push, detail: Detail) {
  switch (push.how) {
    case "implied":
      return `You never said ${detail.claim.replace(/^(there was|the \w+ was) /, "")}. One word suggested it.`;
    case "presupposed":
      return "You spoke as if it were true.";
    case "asserted":
      return "You told her it was true.";
    default:
      return "You offered it, and she took it.";
  }
}

/** The caller's question, with the words that did it underlined. */
function Quoted({ push, id }: { push: Push; id: string }) {
  const words = push.quote.split(" ").map((word) => word.replace(/[^a-z0-9]/gi, "."));
  const found = push.question.match(new RegExp(`\\b${words.join("[^a-z0-9]+")}\\b`, "i"));
  if (!found || found.index === undefined) return <span id={id}>{push.question}</span>;
  const end = found.index + found[0].length;
  return (
    <>
      {push.question.slice(0, found.index)}
      <mark id={id}>{found[0]}</mark>
      {push.question.slice(end)}
    </>
  );
}

function Again({ call, same }: { call: Call; same: boolean }) {
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState("");
  if (call.channel === "phone") {
    return <p className="lead">{same ? "Call back, and ask her better." : "Call back for a new case."}</p>;
  }

  async function again() {
    setBusy(true);
    try {
      await begin(call.channel === "typed" ? "type" : "call", call.next_case);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "That didn't work. Try again.");
      setBusy(false);
    }
  }

  return (
    <>
      <button className="go" onClick={again} disabled={busy} data-demo="again">
        {same ? "Ask her again, better" : "Take a new case"}
      </button>
      <span className="problem" role="alert">
        {problem}
      </span>
    </>
  );
}

function Forget({ code }: { code: string }) {
  const [state, setState] = useState<"idle" | "sure" | "busy">("idle");
  const [problem, setProblem] = useState("");

  async function erase() {
    if (state === "idle") return setState("sure");
    setState("busy");
    try {
      await forget(code);
      go("/");
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "That didn't work. Try again.");
      setState("idle");
    }
  }

  return (
    <>
      <button className="plain" onClick={erase} disabled={state === "busy"}>
        {state === "idle" ? "Delete this call" : "Delete it for good"}
      </button>
      <span className="problem" role="alert">
        {problem}
      </span>
    </>
  );
}
