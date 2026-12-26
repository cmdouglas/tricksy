import { execFileSync } from "node:child_process";
import { expect, test } from "@playwright/test";
import {
  complaints,
  expectToFit,
  newUsername,
  PASSWORD,
  register,
  submitCredentials,
} from "./player";

/** The local stack prints its emails to the API's log. The last link to `page` sent to `address`. */
function mailedPath(address: string, page: string): string | undefined {
  const log = execFileSync("docker", ["compose", "logs", "api", "--no-log-prefix"], {
    cwd: "..",
    encoding: "utf8",
    maxBuffer: 64 * 1024 * 1024,
  });
  const emails = log.split("--- email to ").filter((email) => email.startsWith(`${address} ---`));
  return emails.at(-1)?.match(new RegExp(`/${page}#\\S+`))?.[0];
}

test("add and verify an address, then use it to reset a forgotten password", async ({
  page,
  browser,
}, testInfo) => {
  const shoot = async (name: string) => {
    await expectToFit(page);
    await page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  };
  const problems = complaints(page, /401/);
  const username = await register(page, newUsername());
  // The "+" has to survive a proxy and two servers.
  const address = `${username}+tricksy@example.com`;

  await page.getByRole("link", { name: username }).click();
  await expect(page.getByLabel("Add an address")).toBeVisible();
  await shoot("no-address");
  await page.getByLabel("Add an address").fill(address);
  await page.getByRole("button", { name: "Add" }).click();
  await expect(page.getByRole("status")).toContainText(`on its way to ${address}`);
  await shoot("unverified");

  // On another device, where nobody is signed in.
  const verify = await expectMailed(address, "verify-email");
  const elsewhere = await browser.newPage();
  await elsewhere.goto(new URL(verify, page.url()).href);
  await elsewhere.getByRole("button", { name: "Verify address" }).click();
  await expect(elsewhere.getByRole("heading", { name: "Address verified" })).toBeVisible();
  await page.reload();
  const games = page.getByRole("checkbox", { name: "Email me about games" });
  await games.click();
  await expect(games).toBeEnabled();
  await expect(games).not.toBeChecked();
  await shoot("verified");

  // Muted or not, a reset goes there.
  await elsewhere.goto(new URL("/forgot-password", page.url()).href);
  await elsewhere.getByLabel("Username").fill(username);
  await elsewhere.getByRole("button", { name: "Email me a link" }).click();
  await expect(elsewhere.getByRole("heading", { name: "Check your email" })).toBeVisible();
  await elsewhere.close();

  await page.goto(await expectMailed(address, "reset-password"));
  await shoot("reset");
  await page.getByLabel("New password").fill("a-new-password");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByRole("heading", { name: "Password changed" })).toBeVisible();
  await shoot("changed");
  await page.getByRole("main").getByRole("link", { name: "Sign in" }).click();
  await submitCredentials(page, username, PASSWORD, "Sign in");
  await expect(page.getByRole("alert")).toHaveText("That username and password do not match.");
  await submitCredentials(page, username, "a-new-password", "Sign in");
  await expect(page.getByRole("heading", { name: "Your games" })).toBeVisible();

  await page.getByRole("link", { name: username }).click();
  await page.getByRole("button", { name: `Remove ${address}` }).click();
  await expect(page.getByText(address)).toHaveCount(0);
  expect(problems).toEqual([]);
});

async function expectMailed(address: string, page: string): Promise<string> {
  await expect.poll(() => mailedPath(address, page), `a link to ${page} is mailed`).toBeTruthy();
  return mailedPath(address, page) as string;
}
