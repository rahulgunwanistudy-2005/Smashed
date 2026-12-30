import { Link } from "../Link";
import { useCall } from "../useCall";
import { LivePage } from "./LivePage";
import { RevealPage } from "./RevealPage";

export function CallPage({ code }: { code: string }) {
  const { call, problem, lost } = useCall(code);
  if (problem) {
    return (
      <main className="sheet notice">
        <h1>{problem}</h1>
        <p>Case numbers have six digits, and calls are deleted after 30 days.</p>
        <p>
          <Link href="/">Back to the case</Link>
        </p>
      </main>
    );
  }
  if (!call) {
    return (
      <main className="sheet notice" aria-busy="true">
        <h1>Finding Ruth</h1>
      </main>
    );
  }
  if (call.reveal) return <RevealPage call={call} reveal={call.reveal} />;
  return <LivePage call={call} lost={lost} />;
}
