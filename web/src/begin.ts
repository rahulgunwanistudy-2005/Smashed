import { startTyped } from "./api";
import { call } from "./line";
import { go } from "./route";

/** The case drawn on the front page. */
export const FRONT_CASE = "mill-street";

/** Start a game and open its page. Throws with something worth showing. */
export async function begin(how: "call" | "type", caseId: string) {
  const code = how === "call" ? await call(caseId) : (await startTyped(caseId)).code;
  sessionStorage.setItem("calling", code);
  go(`/case/${code}`);
}
