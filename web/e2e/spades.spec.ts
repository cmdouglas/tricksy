import { type APIRequestContext, type Browser, expect, test } from "@playwright/test";
import {
  complaints,
  expectToFit,
  expectTrickToBeSpreadOut,
  isOver,
  middleOf,
  newUsername,
  PASSWORD,
  register,
  statusOf,
  touch,
} from "./player";

/** Somebody who plays through the API, since no bot plays spades yet. */
async function another(browser: Browser) {
  const { request } = await browser.newContext();
  const username = newUsername();
  const made = await request.post("/api/web/players", { data: { username, password: PASSWORD } });
  expect(made.ok()).toBe(true);
  return { request, username };
}

/** Plays whatever comes first, and bids `bid`, for as long as the game lasts. */
async function keepPlaying(request: APIRequestContext, id: string, bid: number) {
  for (;;) {
    const { status, view } = await (await request.get(`/api/games/${id}`)).json();
    if (status === "COMPLETE") return;
    const moves = view?.legal_moves ?? [];
    const move = moves.find((each: { tricks?: number }) => each.tricks === bid) ?? moves[0];
    if (move) await request.post(`/api/games/${id}/moves`, { data: move });
    else await new Promise((resolve) => setTimeout(resolve, 400));
  }
}

test("four people play a game of spades, set up in the browser", async ({
  page,
  browser,
}, testInfo) => {
  test.setTimeout(240_000);
  const problems = complaints(page, /401/);
  const shots = new Set<string>();
  const shoot = async (name: string) => {
    if (shots.has(name)) return;
    shots.add(name);
    await expectToFit(page);
    await page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  };
  await register(page);
  await page.goto("/?spades=on");
  await page.getByRole("link", { name: "New table" }).click();
  await page.getByRole("radio", { name: "Spades" }).check();
  await shoot("new-table");
  await page.getByRole("link", { name: "Write a new rule set" }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Short");
  await page.getByLabel("Points to win").fill("100");
  await page.getByLabel("Losing score").fill("-100");
  await shoot("rules");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByLabel("House rules").locator("option:checked")).toHaveText("Short");
  await page.getByRole("button", { name: "Start the table" }).click();
  await expect(page.getByRole("heading", { name: /^Spades table / })).toBeVisible();
  await expect(page.getByRole("button", { name: /bot/ })).toHaveCount(0);
  const id = page.url().split("/").at(-1) ?? "";

  // Both of this side bid all thirteen, which they cannot take, so one hand ends the game.
  const others = await Promise.all([1, 2, 3].map(() => another(browser)));
  for (const [i, { request }] of others.entries())
    await request.post(`/api/games/${id}/join`, { data: { seat: i + 1 } });
  const playing = Promise.all(
    others.map(({ request }, i) => keepPlaying(request, id, [1, 13, 0][i] ?? 1)),
  );

  const cards = page.getByRole("group", { name: "Cards" }).getByRole("button");
  const playable = page.locator('[aria-label="Cards"] [aria-disabled="false"]');
  const finger = testInfo.project.name === "phone" ? await touch(page) : page.mouse;
  let turns = 0;
  const news = page.locator("[data-news]");
  while (!(await isOver(page))) {
    // Not there for long, so it may have gone by the time it is asked what it says.
    if (await news.isVisible()) await shoot("news");
    const status = await statusOf(page);
    if (status.includes("Your turn to bid")) {
      await expect(cards).toHaveCount(13);
      await page.getByRole("button", { name: "13", exact: true }).click();
      await shoot("bidding");
      await page.getByRole("button", { name: "Bid 13" }).click();
      await expect(page.getByRole("status")).not.toHaveText(status);
    } else if (/Your turn to (lead|play)/.test(status)) {
      await expectTrickToBeSpreadOut(page);
      const left = await cards.count();
      const card = playable.first();
      if (turns === 1) {
        // By dragging it to the table.
        const from = await middleOf(card);
        await finger.move(from.x, from.y);
        await finger.down();
        await finger.move(from.x, from.y - 30);
        const to = await middleOf(page.locator("[data-aim]"));
        await finger.move(to.x, to.y);
        await expect(page.locator("[data-aim=over]")).toBeVisible();
        await shoot("dragging");
        await finger.up();
      } else {
        await card.click();
        await shoot(`playing-${left}`);
        await page.getByRole("button", { name: /^Play / }).click();
      }
      await expect(cards).toHaveCount(left - 1);
      turns += 1;
    } else await page.waitForTimeout(100);
  }
  await playing;
  expect(turns).toBe(13);
  await expect(page.getByText(/^-260 points to -?\d+\.$/)).toBeVisible();
  await expect(news).toHaveCount(0);
  await shoot("over");

  await page.getByRole("link", { name: "Review the game" }).click();
  await page.getByRole("switch", { name: "Show all hands" }).click();
  await expect(page.getByRole("list", { name: /'s cards$/ })).toHaveCount(4);
  await shoot("review");
  await page.goto("/");
  await expect(page.getByRole("link", { name: new RegExp(`${id} ?Spades`) })).toContainText(
    "You lost",
  );
  await shoot("games");
  expect(problems).toEqual([]);
});
