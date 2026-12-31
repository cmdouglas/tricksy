import { expect, test } from "@playwright/test";
import { complaints, expectToFit, register } from "./player";

test("write a set of house rules, play by it, change it and delete it", async ({
  page,
}, testInfo) => {
  const shoot = async (name: string) => {
    await expectToFit(page);
    await page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  };
  const problems = complaints(page, /40[01]/);
  await register(page);
  await shoot("games");

  await page.getByRole("link", { name: "House rules" }).click();
  await expect(page.getByRole("heading", { name: "Tournament" })).toBeVisible();
  await shoot("prebuilt");
  await page.getByRole("link", { name: "New rule set" }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Thursday nights");
  await page.getByLabel("Marks to win").fill("3");
  await page.getByRole("checkbox", { name: "Nello", exact: true }).uncheck();
  await page.getByRole("checkbox", { name: "Splash" }).check();
  const splash = page.getByRole("group", { name: "Splash" });
  await splash.getByLabel("Fewest doubles to hold").fill("5");
  await shoot("new");

  // Splash may not be harder to bid than plunge.
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("alert")).toContainText("at least as hard");
  await shoot("refused");
  await splash.getByLabel("Fewest doubles to hold").fill("4");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("heading", { name: "Thursday nights" })).toBeVisible();
  await shoot("saved");

  await page.getByRole("link", { name: "Change Thursday nights" }).click();
  await expect(page.getByLabel("Marks to win")).toHaveValue("3");
  await expect(splash.getByLabel("Fewest doubles to hold")).toHaveValue("4");
  await page.getByLabel("Marks to win").fill("2");
  await page.getByRole("button", { name: "Save" }).click();
  // Leaving at once could start a table before the change arrives.
  await expect(page.getByRole("heading", { name: "Thursday nights" })).toBeVisible();

  await page.getByRole("link", { name: "The Tricks Parlor" }).click();
  await page.getByRole("link", { name: "New table" }).click();
  await page.getByLabel("House rules").selectOption("Thursday nights");
  await page.getByRole("button", { name: "Start the table" }).click();
  // The page before it shows the rules too.
  await expect(page.getByRole("heading", { name: /^Table / })).toBeVisible();
  await expect(page.getByText("First to 2 marks")).toBeVisible();
  await expect(page.getByText("Splash: at least 4 doubles")).toBeVisible();
  await shoot("table");
  const table = page.url();

  // The table keeps its rules after they are gone from the list.
  await page.goto("/rules");
  await page.getByRole("button", { name: "Delete Thursday nights" }).click();
  await shoot("deleting");
  await page.getByRole("button", { name: "Yes, delete" }).click();
  await expect(page.getByRole("heading", { name: "Thursday nights" })).toHaveCount(0);
  await page.goto(table);
  await expect(page.getByText("First to 2 marks")).toBeVisible();

  await page.goto("/");
  await page.getByRole("link", { name: "New table" }).click();
  await page.getByLabel("House rules").selectOption("Tournament rules");
  await page.getByRole("button", { name: "Start the table" }).click();
  await expect(page.getByText("Special bids: none")).toBeVisible();
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  // Three bots sit down, one request after another.
  await expect(page.getByRole("status")).toBeVisible({ timeout: 15_000 });
  expect(problems).toEqual([]);
});
