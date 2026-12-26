import { expect, type Page, test } from "@playwright/test";
import {
  anotherPlayer,
  complaints,
  expectToFit,
  expectTrickToBeSpreadOut,
  isOver,
  register,
  statusOf,
  takeTurn,
} from "./player";

/** The default is seven marks, which takes minutes. The page itself offers no choice of rules. */
async function openShortTable(page: Page) {
  const created = await page.request.post("/api/games", {
    data: { seat: 0, house_rules: { marks_to_win: 1 } },
  });
  const { game_id } = await created.json();
  await page.goto(`/games/${game_id}`);
  return game_id as string;
}

test("one person starts a table and plays a whole game against bots", async ({
  page,
}, testInfo) => {
  test.setTimeout(120_000);
  const problems = complaints(page, /401/);
  const shots = new Set<string>();
  const shoot = async (name: string) => {
    if (shots.has(name)) return;
    shots.add(name);
    await expectToFit(page);
    await page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  };
  await register(page);

  await page.getByRole("button", { name: "Start a table" }).click();
  await expect(page.getByRole("heading", { name: /^Table / })).toBeVisible();
  await shoot("lobby");
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  await expect(page.getByRole("status")).toBeVisible();
  await shoot("dealt");

  await openShortTable(page);
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  let turns = 0;
  while (!(await isOver(page))) {
    const status = await statusOf(page);
    if (status.includes("Your turn"))
      await shoot(`turn-${status.match(/(bid|answer|trump|lead|play)/)?.[0]}`);
    if (status.includes("lead")) await expectTrickToBeSpreadOut(page);
    if (await takeTurn(page)) turns += 1;
    else await page.waitForTimeout(100);
  }
  await shoot("over");
  // Only the bid, if their partner bids nello and they sit the hand out.
  expect(turns).toBeGreaterThanOrEqual(1);
  expect(problems).toEqual([]);
});

test("two people join by link and each sees the other's moves", async ({
  page,
  browser,
}, testInfo) => {
  test.setTimeout(120_000);
  const friend = await anotherPlayer(browser, testInfo);
  const [me, them] = [await register(page), await register(friend)];
  await openShortTable(page);
  await page.getByRole("region", { name: "East" }).getByRole("button").click();

  await friend.goto(page.url());
  await friend.getByRole("region", { name: "South" }).getByRole("button").click();
  await expect(page.getByText(them)).toBeVisible();
  await page.getByRole("region", { name: "West" }).getByRole("button").click();

  const people = [
    { page, name: me, other: friend },
    { page: friend, name: them, other: page },
  ];
  let seen = 0;
  while (!(await isOver(page))) {
    for (const person of people) {
      const status = await statusOf(person.page);
      if (!/Your turn to (lead|play)/.test(status)) {
        await takeTurn(person.page);
        continue;
      }
      const tile = person.page.locator('[aria-label="Your hand"] button[aria-pressed]:enabled');
      const domino = await tile.first().getAttribute("aria-label");
      await takeTurn(person.page);
      // On the table, or by now among the tricks already taken.
      const theirs = person.other.getByRole("img", {
        name: new RegExp(`${person.name} .*${domino}`, "i"),
        includeHidden: true,
      });
      await expect(theirs.or(person.other.getByText(/^You (won|lost)$/)).first()).toBeAttached();
      seen += 1;
    }
    await page.waitForTimeout(100);
  }
  await expect(friend.getByRole("heading", { name: /^You (won|lost)$/ })).toBeVisible();
  expect(seen).toBeGreaterThanOrEqual(7);
});

test("a table can be opened by its code, and a wrong one says so", async ({
  page,
  browser,
}, testInfo) => {
  await register(page);
  const id = await openShortTable(page);
  const friend = await anotherPlayer(browser, testInfo);
  await register(friend);
  await friend.getByLabel("Table code").fill(` ${id.toLowerCase()} `);
  await friend.getByRole("button", { name: "Open" }).click();
  await expect(friend.getByRole("heading", { name: `Table ${id}` })).toBeVisible();
  await friend.goto("/games/ZZZZZZ");
  await expect(friend.getByRole("heading", { name: "No such table" })).toBeVisible();
});
