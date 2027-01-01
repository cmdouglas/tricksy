import {
  type APIRequestContext,
  type Browser,
  expect,
  type Page,
  type TestInfo,
  test,
} from "@playwright/test";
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

/** Somebody who plays through the API. */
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

/** Takes a picture the first time each name comes up, and checks that the page fits. */
function camera(page: Page, testInfo: TestInfo) {
  const shots = new Set<string>();
  return async (name: string) => {
    if (shots.has(name)) return;
    shots.add(name);
    await expectToFit(page);
    await page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  };
}

/** Plays to the end of the game and returns the number of cards played. A bid of thirteen
 * ends it in one hand if the game is lost at -100, unless a partner keeps a nil. */
async function bidThirteenAndPlay(
  page: Page,
  testInfo: TestInfo,
  shoot: (name: string) => Promise<void>,
) {
  const cards = page.getByRole("group", { name: "Cards" }).getByRole("button");
  const playable = page.locator('[aria-label="Cards"] [aria-disabled="false"]');
  const finger = testInfo.project.name === "phone" ? await touch(page) : page.mouse;
  let turns = 0;
  const news = page.locator("[data-news]");
  while (!(await isOver(page))) {
    // Not there for long, so it may have gone by the time it is asked what it says.
    if (await news.isVisible()) await shoot("news");
    const status = await statusOf(page);
    const look = page.getByRole("button", { name: "Look at my hand" });
    if (status.includes("Your turn to bid") && (await look.isVisible())) {
      await expect(page.getByRole("img", { name: "13 cards, face down" })).toBeVisible();
      await expect(cards).toHaveCount(0);
      await page.getByRole("button", { name: "Blind nil", exact: true }).click();
      await shoot("face-down");
      await look.click();
      await page.getByRole("button", { name: "Look", exact: true }).click();
      await expect(look).toHaveCount(0);
    } else if (status.includes("Your turn to bid")) {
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
  return turns;
}

test("four people play a game of spades, set up in the browser", async ({
  page,
  browser,
}, testInfo) => {
  test.setTimeout(240_000);
  const problems = complaints(page, /401/);
  const shoot = camera(page, testInfo);
  await register(page);
  await page.goto("/?spades=on");
  await page.getByRole("link", { name: "New table" }).click();
  await page.getByRole("radio", { name: "Spades" }).check();
  await shoot("new-table");
  await page.getByRole("link", { name: "Write a new rule set" }).click();
  await page.getByRole("textbox", { name: "Name" }).fill("Short");
  await page.getByLabel("Points to win").fill("100");
  await page.getByLabel("Losing score").fill("-100");
  // Nobody is behind at the start, so everybody may bid it, and nobody sees their hand at once.
  await page.getByLabel("Points behind for blind nil").fill("0");
  await page.getByLabel("First lead").selectOption("The lowest club, whoever has it");
  await shoot("rules");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByLabel("House rules").locator("option:checked")).toHaveText("Short");
  await page.getByRole("button", { name: "Start the table" }).click();
  await expect(page.getByRole("heading", { name: /^Spades table / })).toBeVisible();
  const id = page.url().split("/").at(-1) ?? "";

  // Both of this side bid all thirteen, which they cannot take, so one hand ends the game.
  const others = await Promise.all([1, 2, 3].map(() => another(browser)));
  for (const [i, { request }] of others.entries())
    await request.post(`/api/games/${id}/join`, { data: { seat: i + 1 } });
  const playing = Promise.all(
    others.map(({ request }, i) => keepPlaying(request, id, [1, 13, 0][i] ?? 1)),
  );

  const turns = await bidThirteenAndPlay(page, testInfo, shoot);
  await playing;
  await expect(page.getByText(/blind nil/i).first()).toBeAttached();
  expect(turns).toBe(13);
  await expect(page.getByText(/^-260 points to -?\d+\.$/)).toBeVisible();
  await expect(page.locator("[data-news]")).toHaveCount(0);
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

test("one person plays a game of spades with three bots", async ({ page }, testInfo) => {
  test.setTimeout(240_000);
  const problems = complaints(page, /401/);
  const shoot = camera(page, testInfo);
  await register(page);
  // Without nil, which a partner could keep for 100 points, and so save the game for another hand.
  const house_rules = { points_to_win: 100, losing_score: -100, nil: false };
  const created = await page.request.post("/api/games", {
    data: { kind: "spades", seat: 0, house_rules },
  });
  const { game_id } = await created.json();
  await page.goto(`/games/${game_id}`);
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  expect(await bidThirteenAndPlay(page, testInfo, shoot)).toBe(13);
  await expect(page.getByRole("heading", { name: "You lost" })).toBeVisible();
  await expect(page.locator("[data-news]")).toHaveCount(0);
  await shoot("over");
  expect(problems).toEqual([]);
});
