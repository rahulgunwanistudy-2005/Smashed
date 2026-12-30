import { CallPage } from "./pages/CallPage";
import { CasePage } from "./pages/CasePage";
import { HowPage } from "./pages/HowPage";
import { Link } from "./Link";
import { usePath } from "./route";

export function App() {
  const path = usePath();
  const code = path.match(/^\/case\/(\d{6})$/)?.[1];
  if (code) return <CallPage key={code} code={code} />;
  if (path === "/how") return <HowPage />;
  if (path === "/") return <CasePage />;
  return (
    <main className="sheet notice">
      <h1>There's nothing at this address</h1>
      <p>
        <Link href="/">Go to the case</Link>
      </p>
    </main>
  );
}
