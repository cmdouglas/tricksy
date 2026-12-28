import { expect, test } from "@playwright/test";
import { anotherPlayer, complaints, expectToFit, register } from "./player";

test("start a table for a friend, who finds the invitation and sits down", async ({
  page,
  browser,
}, testInfo) => {
  const problems = complaints(page, /401/);
  const [friend, stranger] = [
    await anotherPlayer(browser, testInfo),
    await anotherPlayer(browser, testInfo),
  ];
  const shoot = async (name: string, of = page) => {
    await expectToFit(of);
    await of.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  };
  await register(page);
  const them = await register(friend);
  await register(stranger);

  await page.getByRole("link", { name: "New table" }).click();
  await shoot("empty");
  await page.getByRole("radio", { name: "Only people I invite" }).check();
  await expect(page.getByRole("radio", { name: "Only the players" })).toBeChecked();
  await page.getByRole("searchbox", { name: "Find a player" }).fill(them.slice(0, -1));
  await expect(page.getByRole("button", { name: them })).toBeVisible();
  await shoot("found");
  await page.getByRole("button", { name: them }).click();

  // Writing rules on the way keeps the rest, and chooses them.
  await page.getByRole("link", { name: "Write a new rule set" }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Quick");
  await page.getByLabel("Marks to win").fill("1");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByLabel("House rules").locator("option:checked")).toHaveText("Quick");
  await expect(page.getByRole("button", { name: `Do not invite ${them}` })).toBeVisible();
  await shoot("filled");
  await page.getByRole("button", { name: "Start the table" }).click();
  await expect(page.getByRole("heading", { name: /^Table / })).toBeVisible();
  await expect(page.getByRole("list", { name: "Invited" })).toContainText(them);
  await expect(page.getByText("First to 1 mark")).toBeVisible();
  await expect(page.getByText(/only its players can review it/)).toBeVisible();
  await shoot("table");

  await stranger.goto(page.url());
  await expect(stranger.getByRole("heading", { name: "Not your table" })).toBeVisible();

  await friend.reload();
  await expect(friend.getByText(/has invited you to/)).toBeVisible();
  await shoot("invitation", friend);
  await friend.getByRole("link", { name: "Choose a seat" }).click();
  await friend.getByRole("region", { name: "South" }).getByRole("button").click();
  await expect(page.getByRole("region", { name: "South" })).toContainText(them);
  await expect(page.getByRole("list", { name: "Invited" })).toHaveCount(0);
  expect(problems).toEqual([]);
});
