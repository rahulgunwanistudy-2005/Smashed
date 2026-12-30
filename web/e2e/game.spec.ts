import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

const SMASHED = "How fast was the van going when it smashed into the car?";

async function start(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Type your questions" }).click();
  await expect(page.getByRole("log")).toContainText("I heard a bang.");
}

async function ask(page: Page, question: string, answer: string | RegExp) {
  await page.getByLabel("Your question").fill(question);
  await page.keyboard.press("Enter");
  await expect(page.getByRole("log")).toContainText(answer);
}

async function finish(page: Page) {
  await page.getByRole("button", { name: "That's all" }).click();
}

async function accessible(page: Page) {
  const { violations } = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
  expect(violations.map((v) => `${v.id}: ${v.nodes[0]?.html}`)).toEqual([]);
}

test("one loaded word is traced back to the question that held it", async ({ page }) => {
  await start(page);
  await ask(page, SMASHED, "Smashed... yes. I think there was broken glass.");
  await expect(page.getByText("She never lied")).toHaveCount(0);
  await expect(page.locator(".false")).toHaveCount(0);
  await accessible(page);

  await finish(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("She never lied. You did this.");
  await expect(page.locator("blockquote")).toHaveText(SMASHED);
  await expect(page.locator("mark")).toHaveText("smashed");
  await expect(page.locator(".painted-line path")).toHaveCSS("stroke-dashoffset", "0px");
  await accessible(page);

  await page.getByRole("button", { name: /^fast/ }).click();
  await expect(page.getByRole("button", { name: /^fast/ })).toHaveAttribute("aria-pressed", "true");
});

test("fair questions leave every word hers", async ({ page }) => {
  await start(page);
  await ask(page, "What time was it?", "It was just after nine");
  await finish(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Every word of this is hers.");
  await expect(page.locator(".painted-line")).toHaveCount(0);

  await page.getByRole("button", { name: "Take a new case" }).click();
  await expect(page.getByRole("log")).toContainText("I heard a clatter.");
});

test("the whole game works from the keyboard", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Type your questions" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByLabel("Your question")).toBeFocused();
  await page.keyboard.type("Was there a passenger?");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("log")).toContainText("passenger.");
  await expect(page.getByLabel("Your question")).toBeFocused();
  await page.keyboard.type("That's all");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("you made her wonder");
});

test("a deleted call is gone", async ({ page }) => {
  await start(page);
  await ask(page, SMASHED, "glass");
  await finish(page);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("You did this");
  const address = page.url();
  await page.getByRole("button", { name: "Delete this call" }).click();
  await page.getByRole("button", { name: "Delete it for good" }).click();
  await expect(page).toHaveURL("/");
  await page.goto(address);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("No case with that number.");
});

test("a wrong case number says so", async ({ page }) => {
  await page.goto("/");
  await page.getByLabel("Already called?").fill("000000");
  await page.getByRole("button", { name: "Open the case" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("No case with that number.");
});

test("the line is simply there when motion is reduced", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await start(page);
  await ask(page, SMASHED, "glass");
  await finish(page);
  const line = page.locator(".painted-line path");
  await expect(line).toHaveCSS("animation-name", "none");
  await expect(line).toHaveCSS("stroke-dashoffset", "0px");
});

for (const path of ["/", "/how"]) {
  test(`${path} is accessible and fits a phone`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await accessible(page);
    const spare = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    expect(spare).toBeLessThanOrEqual(0);
  });
}
