import { type FormEvent, useEffect, useState } from "react";
import { getSite, type Site } from "../api";
import { begin, FRONT_CASE } from "../begin";
import { Link } from "../Link";
import { Painted } from "../Painted";
import { prettyNumber } from "../phone";
import { go } from "../route";
import { Scene } from "../Scene";

export function CasePage() {
  const [site, setSite] = useState<Site | null>(null);
  const [busy, setBusy] = useState<"call" | "type" | null>(null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    getSite().then(setSite, (error: Error) => setProblem(error.message));
  }, []);

  async function open(how: "call" | "type") {
    setBusy(how);
    setProblem("");
    try {
      await begin(how, FRONT_CASE);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "That didn't work. Try again.");
      setBusy(null);
    }
  }

  const phone = site?.phone_number ?? "";
  return (
    <main className="road case">
      <div className="lane story">
        <h1>
          A van hit a parked car on Mill Street last night, then drove off. Ruth saw it.
        </h1>
        <p className="lead">
          Call her and find out what happened. You have ten questions.
        </p>

        <div className="actions">
          {phone && (
            <a className="dial" href={`tel:${phone}`}>
              Call Ruth
            </a>
          )}
          {site?.browser_calls && (
            <button className="go" onClick={() => open("call")} disabled={busy !== null} data-demo="call">
              {busy === "call" ? "Calling Ruth" : "Call from this page"}
            </button>
          )}
          <button
            className={site && !site.browser_calls ? "go" : "plain"}
            onClick={() => open("type")}
            disabled={busy !== null || !site}
            data-demo="type"
          >
            {busy === "type" ? "Finding Ruth" : "Type your questions"}
          </button>
        </div>
        <p className="problem" role="alert">
          {problem}
        </p>
        {phone && <p className="small">Or dial {prettyNumber(phone)} from any phone.</p>}
        {site && !phone && (
          <p className="small">The phone line isn't open yet. Ruth will answer in writing.</p>
        )}
      </div>

      <div className="lane far">
        <Scene />
        <Painted number={phone} />
      </div>

      <footer className="foot">
        <FindCase />
        <p className="small">
          Ruth is an AI voice and the case is made up. Phone calls are recorded and deleted after 30
          days. <Link href="/how">How it works</Link>
        </p>
      </footer>
    </main>
  );
}

function FindCase() {
  const [code, setCode] = useState("");
  const digits = code.replace(/\D/g, "");

  function open(event: FormEvent) {
    event.preventDefault();
    if (digits.length === 6) go(`/case/${digits}`);
  }

  return (
    <form className="find" onSubmit={open}>
      <label htmlFor="code">Already called? Type in your case number.</label>
      <span>
        <input
          id="code"
          inputMode="numeric"
          autoComplete="off"
          placeholder="6 digits"
          maxLength={7}
          value={code}
          onChange={(event) => setCode(event.target.value)}
        />
        <button className="plain" disabled={digits.length !== 6}>
          Open the case
        </button>
      </span>
    </form>
  );
}
