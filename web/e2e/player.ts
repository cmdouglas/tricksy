import {
  type Browser,
  type BrowserContextOptions,
  expect,
  type Locator,
  type Page,
  type TestInfo,
} from "@playwright/test";

export const PASSWORD = "correct-horse-battery";

export const newUsername = () => `e2e-${crypto.randomUUID().slice(0, 12)}`;

export async function submitCredentials(
  page: Page,
  username: string,
  password: string,
  button: string,
) {
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: button }).click();
}

export async function register(page: Page, username = newUsername()) {
  await page.goto("/register");
  await submitCredentials(page, username, PASSWORD, "Create account");
  await expect(page.getByRole("heading", { name: "Your games" })).toBeVisible();
  return username;
}

/** Somebody else, in a browser of their own. */
export async function anotherPlayer(browser: Browser, testInfo: TestInfo) {
  const context = await browser.newContext(testInfo.project.use as BrowserContextOptions);
  return context.newPage();
}

/** What the page says is happening, or nothing once the game is over. */
export async function statusOf(page: Page): Promise<string> {
  const text = page.getByRole("status").textContent({ timeout: 500 });
  return (await text.catch(() => null)) ?? "";
}

/** Makes the simplest move on offer, if it is this player's turn. */
export async function takeTurn(page: Page): Promise<boolean> {
  const status = page.getByRole("status");
  const text = await statusOf(page);
  if (!text.includes("Your turn")) return false;
  const press = (name: string | RegExp) =>
    page.getByRole("button", { name }).first().click({ timeout: 5_000 });
  if (text.includes("cannot pass")) {
    await press("30");
    await press("Bid 30");
  } else if (text.includes("to bid")) await press("Pass");
  else if (text.includes("to answer")) await press("Refuse");
  else if (text.includes("to choose")) {
    await press("Sixes");
    await press(/^Play with/);
  } else {
    await page.locator('[aria-label="Your hand"] button[aria-disabled="false"]').first().click();
    await press(/^Play \d-\d/);
  }
  await expect(status.or(page.getByText(/^You (won|lost)$/)).first()).not.toHaveText(text);
  return true;
}

export const isOver = (page: Page) =>
  page.getByRole("heading", { name: /^You (won|lost)$/ }).isVisible();

/** Whatever the page complained of, but for the 4xx answers that a test expects. */
export function complaints(page: Page, expected: RegExp = /$^/): string[] {
  const found: string[] = [];
  page.on("pageerror", (error) => found.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error" && !expected.test(message.text())) found.push(message.text());
  });
  return found;
}

export async function expectTrickToBeSpreadOut(page: Page) {
  // Found and measured in one go. Between two steps the next trick can replace this one, and tiles that
  // have left the page all say that they are at 0,0.
  const corners = await page.evaluate(() =>
    Array.from(document.querySelectorAll('[role="img"][aria-label*=" played "]'), (tile) => {
      const { x, y } = tile.getBoundingClientRect();
      return `${x},${y}`;
    }),
  );
  expect(new Set(corners).size, "each tile has a place of its own").toBe(corners.length);
}

/** Only the player who took the last trick leads, so it ends up with them. */
export async function expectTrickToBeMine(page: Page) {
  await expect
    .poll(() =>
      page.evaluate(() => {
        const mine = document.querySelector('[data-to-act][data-place="bottom"]');
        const tile = document.querySelector('[role="img"][aria-label*=" played "]');
        if (!mine || !tile) return "missing";
        const [seat, { x, y, width, height }] = [
          mine.getBoundingClientRect(),
          tile.getBoundingClientRect(),
        ];
        const isNear =
          Math.abs(x + width / 2 - seat.x - seat.width / 2) < 40 &&
          Math.abs(y + height / 2 - seat.y - seat.height / 2) < 40;
        return isNear ? "taken" : "on the table";
      }),
    )
    .toBe("taken");
}

export async function expectToFit(page: Page) {
  const over = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  expect(over, "nothing runs off the side").toBeLessThanOrEqual(0);
}

export async function middleOf(tile: Locator) {
  const box = await tile.boundingBox();
  if (!box) throw new Error("the tile is not on the page");
  return { x: box.x + box.width / 2, y: box.y + box.height / 2 };
}

/** A finger that works like Playwright's mouse, which has no touch that drags. */
export async function touch(page: Page) {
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
