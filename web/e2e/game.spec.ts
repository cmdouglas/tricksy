import { expect, type Locator, type Page, test } from "@playwright/test";
import {
  anotherPlayer,
  complaints,
  expectToFit,
  expectTrickToBeMine,
  expectTrickToBeSpreadOut,
  isOver,
  register,
  statusOf,
  takeTurn,
} from "./player";

/** The default is seven marks, which takes minutes. */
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
  browser,
}, testInfo) => {
  test.setTimeout(180_000);
  const problems = complaints(page, /401/);
  const shots = new Set<string>();
  const shoot = async (name: string) => {
    if (shots.has(name)) return;
    shots.add(name);
    await expectToFit(page);
    await page.screenshot({ path: testInfo.outputPath(`${name}.png`), fullPage: true });
  };
  await register(page);

  await page.getByRole("link", { name: "New table" }).click();
  await page.getByRole("button", { name: "Start the table" }).click();
  await expect(page.getByRole("heading", { name: /^Table / })).toBeVisible();
  await shoot("lobby");
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  // Three bots sit down, one request after another.
  await expect(page.getByRole("status")).toBeVisible({ timeout: 15_000 });
  await shoot("dealt");

  const id = await openShortTable(page);
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  let turns = 0;
  const news = page.locator("[data-news]");
  while (!(await isOver(page))) {
    // Not there for long, so it may have gone by the time it is asked what it says.
    if (await news.isVisible()) await shoot("contract");
    const status = await statusOf(page);
    if (status.includes("Your turn"))
      await shoot(`turn-${status.match(/(bid|answer|trump|lead|play)/)?.[0]}`);
    if (status.includes("lead")) await expectTrickToBeSpreadOut(page);
    if (status.includes("You took the trick. Your turn")) await expectTrickToBeMine(page);
    if (await takeTurn(page)) turns += 1;
    else await page.waitForTimeout(100);
  }
  await expect(news).toHaveAttribute("data-news", /^(You won|You lost|Skunked)$/);
  // Once it has faded in.
  await page.waitForTimeout(1_000);
  await shoot("result");
  await expect(news).toHaveCount(0);
  await shoot("over");
  const result =
    (await page.getByRole("heading", { name: /^You (won|lost)$/ }).textContent()) ?? "";
  await page.getByRole("link", { name: "Review the game" }).click();
  await expect(page.getByText("Bidding", { exact: true })).toBeVisible();
  await expect(page.getByRole("list", { name: /'s tiles$/ }).getByRole("listitem")).toHaveCount(7);
  await shoot("review-bidding");
  await page.getByRole("button", { name: "Next trick" }).click();
  await page.getByRole("switch", { name: "Show all hands" }).click();
  await expect(page.getByRole("list", { name: /'s tiles$/ })).toHaveCount(4);
  await page.getByLabel("Seen by").selectOption({ index: 1 });
  await shoot("review-open");
  const next = page.getByRole("button", { name: "Next trick" });
  const [, last] = (await page.getByText(/^Trick 1 of \d$/).textContent())?.split(" of ") ?? [];
  for (let trick = 2; trick <= Number(last); trick += 1) {
    await next.click();
    await expect(page.getByText(`Trick ${trick} of ${last}`)).toBeVisible();
  }
  await expect(next).toBeDisabled();
  await expect(page.getByText(/ take [1-9] marks?\.$/)).toBeVisible();
  await shoot("review-end");

  const stranger = await anotherPlayer(browser, testInfo);
  await register(stranger);
  await stranger.goto(`/games/${id}`);
  await expect(stranger.getByRole("heading", { name: `Review of ${id}` })).toBeVisible();
  await expect(stranger.getByRole("list", { name: /'s tiles$/ })).toHaveCount(1);
  await page.goto("/");
  // The last bid can have been worth more than the one mark it takes.
  const finished = page.getByRole("listitem").filter({ hasText: result });
  await expect(finished).toContainText(
    result === "You won" ? /[1-9] marks?.*0 marks/ : /0 marks.*[1-9] mark/,
  );
  await shoot("games");
  // Only the bid, if their partner bids nello and they sit the hand out.
  expect(turns).toBeGreaterThanOrEqual(1);
  expect(problems).toEqual([]);
});

test("two people join by link and each sees the other's moves", async ({
  page,
  browser,
}, testInfo) => {
  test.setTimeout(180_000);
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
      const tile = person.page.locator('[aria-label="Your hand"] button[aria-disabled="false"]');
      const domino = await tile.first().getAttribute("aria-label");
      await takeTurn(person.page);
      // On the table, or by now among the tricks already taken.
      const theirs = person.other.getByRole("img", {
        name: new RegExp(`${person.name} .*${domino}`, "i"),
        includeHidden: true,
      });
      // Their page asks every few seconds, and a busy server can be slow to answer.
      await expect(theirs.or(person.other.getByText(/^You (won|lost)$/)).first()).toBeAttached({
        timeout: 15_000,
      });
      seen += 1;
    }
    await page.waitForTimeout(100);
  }
  await expect(friend.getByRole("heading", { name: /^You (won|lost)$/ })).toBeVisible();
  // A hand can be decided by its first trick.
  expect(seen).toBeGreaterThanOrEqual(2);
});

test("the hand can be laid out by dragging, even as the others move", async ({
  page,
}, testInfo) => {
  await register(page);
  await openShortTable(page);
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  const tiles = page.getByRole("group", { name: "Tiles" }).getByRole("button");
  await expect(tiles).toHaveCount(7);
  const names = () => tiles.evaluateAll((all) => all.map((tile) => tile.ariaLabel));
  const before = await names();

  // North deals, so all three bots bid while the tile is in the air.
  const finger = testInfo.project.name === "phone" ? await touch(page) : page.mouse;
  const [first, sixth] = [await middleOf(tiles.nth(0)), await middleOf(tiles.nth(5))];
  await finger.move(first.x, first.y);
  await finger.down();
  await finger.move(first.x + 20, first.y + 2);
  await finger.move(sixth.x + 5, sixth.y - 15);
  await expect(page.getByRole("status")).toContainText("Your turn", { timeout: 15_000 });
  await page.screenshot({ path: testInfo.outputPath("dragging.png"), fullPage: true });
  await finger.up();

  const after = [...before.slice(1, 6), before[0], before[6]];
  await expect.poll(names).toEqual(after);
  await page.reload();
  await expect(tiles).toHaveCount(7);
  expect(await names()).toEqual(after);
});

test("the highlighting can be switched off, and stays off", async ({ page }) => {
  await register(page);
  await openShortTable(page);
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  const count = page.getByRole("switch", { name: "Count" });
  const pip = count.locator("circle").first();
  const colour = () => pip.evaluate((element) => getComputedStyle(element).fill);
  await expect(count).toBeChecked();
  const green = await colour();
  await count.click();
  expect(await colour()).not.toBe(green);
  await page.reload();
  await expect(count).not.toBeChecked();
  await expect(page.getByRole("switch", { name: "Trumps" })).toBeChecked();
  await expectToFit(page);
});

test("a tile can be played by dropping it on the table", async ({ page }, testInfo) => {
  test.setTimeout(60_000);
  const isPhone = testInfo.project.name === "phone";
  await register(page);
  const start = async () => {
    await openShortTable(page);
    await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  };
  await start();
  const status = page.getByRole("status");
  while (!/Your turn to (lead|play)/.test(await statusOf(page))) {
    // A bot's bid of a mark can be settled, and the game with it, before this player has a turn.
    if (await isOver(page)) await start();
    // If a partner bids nello there is nothing to play, so this wins the bid itself.
    const thirtyOneOrMore = page.getByRole("button", { name: /^3\d$/ }).first();
    if ((await statusOf(page)).includes("to bid")) {
      if (await thirtyOneOrMore.isVisible()) {
        await thirtyOneOrMore.click();
        await page.getByRole("button", { name: /^Bid 3\d$/ }).click();
        await expect(status).not.toContainText("to bid");
      } else await takeTurn(page);
    } else if (!(await takeTurn(page))) await page.waitForTimeout(100);
  }

  const tiles = page.getByRole("group", { name: "Tiles" }).getByRole("button");
  const tile = page.locator('[aria-label="Tiles"] [aria-disabled="false"]').first();
  const count = await tiles.count();
  const name = await tile.getAttribute("aria-label");
  const finger = isPhone ? await touch(page) : page.mouse;
  const drop = async (shot?: string) => {
    // It may still be sliding back into the hand.
    await tile.click({ trial: true });
    const from = await middleOf(tile);
    await finger.move(from.x, from.y);
    await finger.down();
    // Straight up, which on a phone would otherwise scroll the page.
    await finger.move(from.x, from.y - 30);
    const to = await middleOf(page.locator("[data-aim]"));
    await finger.move(to.x + 10, to.y + 40);
    await expect(page.locator("[data-aim=over]")).toBeVisible();
    if (shot) await page.screenshot({ path: testInfo.outputPath(shot), fullPage: true });
    await finger.up();
  };

  await page.route("**/moves", (route) => route.abort(), { times: 1 });
  await drop();
  await expect(page.getByRole("alert")).toContainText("Cannot reach the server");
  await expect(tiles).toHaveCount(count);

  await drop("dropping.png");
  await expect(tiles).toHaveCount(count - 1);
  await expect(
    page
      .getByRole("img", { name: new RegExp(`^you (played )?${name}$`, "i"), includeHidden: true })
      .first(),
  ).toBeAttached();
});

async function middleOf(tile: Locator) {
  const box = await tile.boundingBox();
  if (!box) throw new Error("the tile is not on the page");
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/** A finger that works like Playwright's mouse, which has no touch that drags. */
async function touch(page: Page) {
  const browser = await page.context().newCDPSession(page);
  let [x, y, isDown] = [0, 0, false];
  const send = (type: "touchStart" | "touchMove" | "touchEnd") =>
    browser.send("Input.dispatchTouchEvent", {
      type,
      touchPoints: type === "touchEnd" ? [] : [{ x, y }],
    });
  return {
    move: async (toX: number, toY: number) => {
      [x, y] = [toX, toY];
      if (isDown) await send("touchMove");
    },
    down: async () => {
      isDown = true;
      await send("touchStart");
    },
    up: async () => {
      isDown = false;
      await send("touchEnd");
    },
  };
}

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

test("each turn that comes round dings once, however many tabs are open", async ({
  page,
  context,
}) => {
  test.setTimeout(180_000);
  // Each ding, and the sample, is two notes.
  await context.addInitScript(() => {
    const start = OscillatorNode.prototype.start;
    OscillatorNode.prototype.start = function (when) {
      document.documentElement.dataset.notes = String(
        Number(document.documentElement.dataset.notes ?? 0) + 1,
      );
      start.call(this, when);
    };
  });
  const problems = complaints(page, /401/);
  const notesIn = (tab: Page) =>
    tab.evaluate(() => Number(document.documentElement.dataset.notes ?? 0));

  await register(page);
  await page.getByRole("switch", { name: "Ding when it is my turn" }).click();
  expect(await notesIn(page)).toBe(2);
  await openShortTable(page);
  // Pressing something is what lets a page make a sound.
  await page.getByRole("heading", { level: 1 }).click();
  const list = await context.newPage();
  await list.goto("/");
  await list.getByRole("heading", { name: "Your games" }).click();
  await expect(list.getByRole("switch")).toBeChecked();

  await page.bringToFront();
  await page.getByRole("button", { name: "Fill the empty seats with bots" }).click();
  let titled = false;
  while (!(await isOver(page))) {
    if ((await statusOf(page)).includes("Your turn") && !titled) {
      await expect(page).toHaveTitle("\u25cf Your turn");
      await expect(page).toHaveTitle(/ - The Tricks Parlor$/);
      titled = true;
    }
    if (!(await takeTurn(page))) await page.waitForTimeout(100);
  }
  const turns = await page.evaluate(() =>
    localStorage.getItem("tricksy.dinged")?.trim().split(" "),
  );
  // Nobody can say how many turns there will be, but every one that was dinged for was heard once.
  expect(titled).toBe(true);
  expect(turns?.length).toBeGreaterThanOrEqual(1);
  expect((await notesIn(page)) + (await notesIn(list))).toBe(2 * (turns?.length ?? 0));
  expect(problems).toEqual([]);
});
