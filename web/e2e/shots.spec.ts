import { expect, test } from "@playwright/test";

// Not a test: pictures of every page, for looking at. Run with SHOTS=1.
test.skip(!process.env.SHOTS, "set SHOTS=1 to take pictures");

const SIZES = { desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } };

for (const [name, viewport] of Object.entries(SIZES)) {
  test(`pictures: ${name}`, async ({ page }) => {
    await page.setViewportSize(viewport);
    const shoot = (what: string, fullPage = false) =>
      page.screenshot({ path: `../.shots/${what}-${name}.png`, fullPage });
    const ask = async (question: string, answer: string) => {
      await page.getByLabel("Your question").fill(question);
      await page.keyboard.press("Enter");
      await expect(page.getByRole("log")).toContainText(answer);
    };

    await page.goto("/");
    await page.evaluate(() => document.fonts.ready);
    await shoot("case");
    await page.goto("/how");
    await shoot("how", true);

    await page.goto("/");
    await page.getByRole("button", { name: "Type your questions" }).click();
    await ask("What did you hear?", "just the one bang");
    await ask("How fast was the van going when it smashed into the car?", "broken glass");
    await ask("Was the driver wearing a red hat?", "red hat");
    await ask("What color was the driver's hat?", "The driver was wearing a red hat.");
    await shoot("live");
    await page.getByRole("button", { name: "That's all" }).click();
    await expect(page.locator("blockquote")).toBeVisible();
    await page.waitForTimeout(1800);
    await shoot("reveal", name === "phone");
    await page.getByRole("button", { name: /^wearing/ }).click();
    await page.waitForTimeout(1800);
    await shoot("reveal-hat");
  });
}
