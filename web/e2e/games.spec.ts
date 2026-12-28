import { expect, test } from "@playwright/test";
import { expectToFit, register } from "./player";

test("the front page shows ten games, and links to the rest a page at a time", async ({
  page,
}, testInfo) => {
  await register(page);
  const codes: string[] = [];
  for (let i = 0; i < 21; i += 1) {
    const created = await page.request.post("/api/games", { data: { seat: 0 } });
    codes.unshift((await created.json()).game_id);
  }
  await page.reload();
  const shown = page.getByRole("listitem").locator(".code");
  await expect(shown).toHaveText(codes.slice(0, 10));

  await page.getByRole("link", { name: "Show all 21 active games" }).click();
  await expect(page.getByRole("heading", { name: "Active games" })).toBeVisible();
  await expect(shown).toHaveText(codes.slice(0, 20));
  await page.getByRole("link", { name: "Next" }).click();
  await expect(shown).toHaveText(codes.slice(20));
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("second-page.png"), fullPage: true });
  await expectToFit(page);

  await page.goBack();
  await expect(shown).toHaveText(codes.slice(0, 20));
});
