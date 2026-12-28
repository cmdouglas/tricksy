import { expect, test } from "@playwright/test";
import { complaints, expectToFit, newUsername, PASSWORD, submitCredentials } from "./player";

test("register, see a game, sign out and sign in again", async ({ page }, testInfo) => {
  const shoot = (name: string) =>
    page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  const username = newUsername();
  // Being asked who you are before signing in is a 401.
  const problems = complaints(page, /401/);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await shoot("sign-in");
  await page.getByRole("link", { name: "Create an account" }).click();
  await shoot("register");
  await submitCredentials(page, username, PASSWORD, "Create account");
  await expect(page.getByText("You are not in any games yet.")).toBeVisible();

  const [cookie] = await page.context().cookies();
  expect(cookie).toMatchObject({ name: "tricksy_session", httpOnly: true, sameSite: "Strict" });

  const created = await page.request.post("/api/games", { data: { seat: 2 } });
  const { game_id } = await created.json();
  await page.reload();
  await expect(page.getByRole("listitem")).toHaveText(
    `${game_id}${username} & open seatopen seat & open seat`,
  );
  await shoot("games");

  await page.getByRole("button", { name: "Sign out" }).click();
  await submitCredentials(page, username, "not-the-password", "Sign in");
  await expect(page.getByRole("alert")).toHaveText("That username and password do not match.");
  await shoot("refused");
  await submitCredentials(page, username, PASSWORD, "Sign in");
  await expect(page.getByText(game_id)).toBeVisible();

  await expectToFit(page);
  expect(problems).toEqual([]);
});
