import { expect, type Page, test } from "@playwright/test";

const PASSWORD = "correct-horse-battery";

async function signInWith(page: Page, username: string, password: string, button: string) {
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: button }).click();
}

test("register, see a game, sign out and sign in again", async ({ page }, testInfo) => {
  const shoot = (name: string) =>
    page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  const username = `e2e-${crypto.randomUUID().slice(0, 12)}`;
  const problems: string[] = [];
  page.on("pageerror", (error) => problems.push(error.message));
  page.on("console", (message) => {
    // Chrome reports every 4xx, and being asked who you are before signing in is one.
    if (message.type() === "error" && !message.text().includes("401"))
      problems.push(message.text());
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await shoot("sign-in");
  await page.getByRole("link", { name: "Create an account" }).click();
  await shoot("register");
  await signInWith(page, username, PASSWORD, "Create account");
  await expect(page.getByText("You are not in any games yet.")).toBeVisible();

  const [cookie] = await page.context().cookies();
  expect(cookie).toMatchObject({ name: "tricksy_session", httpOnly: true, sameSite: "Strict" });

  // The page cannot create a table yet (ROADMAP.md 8.4), so ask the API, as this same player.
  const created = await page.request.post("/api/games", { data: { seat: 2 } });
  const { game_id } = await created.json();
  await page.reload();
  await expect(page.getByRole("listitem")).toHaveText(`${game_id}You are South`);
  await shoot("games");

  await page.getByRole("button", { name: "Sign out" }).click();
  await signInWith(page, username, "not-the-password", "Sign in");
  await expect(page.getByRole("alert")).toHaveText("That username and password do not match.");
  await shoot("refused");
  await signInWith(page, username, PASSWORD, "Sign in");
  await expect(page.getByText(game_id)).toBeVisible();

  const width = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(width, "nothing runs off the side").toBeLessThanOrEqual(0);
  expect(problems).toEqual([]);
});
