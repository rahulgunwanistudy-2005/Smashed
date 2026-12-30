import { type FormEvent, useEffect, useRef, useState } from "react";
import { ask, type Call, type Turn } from "../api";
import { hangUp, mute, useLine } from "../line";
import { Link } from "../Link";

/** The officer's sheet. Ruth's words are the page; everything else is small. No hints here. */
export function LivePage({ call, lost }: { call: Call; lost: boolean }) {
  const end = useRef<HTMLDivElement>(null);
  const latest = call.transcript.at(-1)?.text;
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [latest]);

  const over = call.status === "ended";
  return (
    <main className="sheet live">
      <header>
        <h1>Ruth's statement</h1>
        <p className="small">{call.case.place}</p>
      </header>

      <div className="statement" role="log" aria-live="polite" data-demo="statement">
        {call.transcript.map((turn, index) => (
          <Said key={index} turn={turn} />
        ))}
        {call.transcript.length === 0 && <p className="small">Ringing.</p>}
        {over && (
          <p className="small">
            The call ended before you asked Ruth anything. <Link href="/">Start again</Link>
          </p>
        )}
        <div className="end" ref={end} />
      </div>

      {!over && (
        <div className="controls">
          <p className="small" role="status">
            {lost ? "Lost the connection to this page. Reconnecting." : left(call)}
          </p>
          {call.channel === "typed" ? <Ask call={call} /> : <OnTheLine />}
        </div>
      )}
    </main>
  );
}

function left(call: Call) {
  if (call.status === "closing") return "Ruth is giving her last statement.";
  const n = call.questions_left;
  return `${n} ${n === 1 ? "question" : "questions"} left. Say “that's all” when you have enough.`;
}

function Said({ turn }: { turn: Turn }) {
  if (turn.who === "ruth") return <p className="ruth">{turn.text}</p>;
  if (turn.who === "you") {
    return (
      <p className="you">
        <span className="hidden">You asked: </span>
        {turn.text}
      </p>
    );
  }
  return (
    <p className="inspector">
      <span className="hidden">Inspector Cole: </span>
      {turn.text}
    </p>
  );
}

function OnTheLine() {
  const line = useLine();
  if (line.status === "failed") return <p role="alert">{line.problem}</p>;
  if (line.status !== "open") return null;
  return (
    <div className="actions">
      <button className="plain" aria-pressed={line.muted} onClick={() => mute(!line.muted)}>
        {line.muted ? "Unmute" : "Mute"}
      </button>
      <button className="plain" onClick={hangUp}>
        Hang up
      </button>
    </div>
  );
}

function Ask({ call }: { call: Call }) {
  const [text, setText] = useState("");
  const [problem, setProblem] = useState("");
  const field = useRef<HTMLInputElement>(null);
  const closing = call.status === "closing";

  async function send(question: string) {
    if (!question.trim()) return;
    setProblem("");
    try {
      await ask(call.code, question.trim());
      setText("");
      field.current?.focus();
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "That didn't send. Try again.");
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void send(text);
  }

  return (
    <form className="ask" onSubmit={submit}>
      <label className="hidden" htmlFor="question">
        Your question
      </label>
      <input
        id="question"
        ref={field}
        autoFocus
        autoComplete="off"
        maxLength={300}
        placeholder="Ask Ruth a question"
        value={text}
        disabled={closing}
        onChange={(event) => setText(event.target.value)}
        data-demo="question"
      />
      <button className="ink" disabled={closing || !text.trim()} data-demo="ask">
        Ask
      </button>
      <button type="button" className="plain" disabled={closing} onClick={() => send("That's all")} data-demo="finish">
        That's all
      </button>
      <p className="problem" role="alert">
        {problem}
      </p>
    </form>
  );
}
