import { screen, within } from "@testing-library/react";
import { expect, test } from "vitest";
import { ALICE, open, SIGNED_OUT, serve } from "./test-app";

const HOME = "a+b@example.com";
const PATH = `/api/players/me/contacts/${encodeURIComponent(HOME)}`;
const contacts = (...given: object[]): [number, unknown] => [
  200,
  { contacts: given.map((it) => ({ kind: "email", address: HOME, notify: true, ...it })) },
];
const refusal = (code: string): [number, unknown] => [409, { error: { code, message: "no" } }];

function account(answers: Parameters<typeof serve>[0]) {
  const server = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": [200, { games: [] }],
    "GET /api/players/me/contacts": contacts(),
    ...answers,
  });
  return { user: open("/account"), ...server };
}

test("adding an address also sends the link that verifies it", async () => {
  const { user, answers, sent } = account({
    "GET /api/players/me/contacts": [200, { contacts: [] }],
    "POST /api/players/me/contacts": [201, {}],
    [`POST ${PATH}/verification`]: [202, null],
  });
  await user.type(await screen.findByLabelText("Add an address"), HOME);
  answers["GET /api/players/me/contacts"] = contacts({ verified: false });
  await user.click(screen.getByRole("button", { name: "Add" }));

  expect((await screen.findByRole("status")).textContent).toContain(`on its way to ${HOME}`);
  expect(await screen.findByText(/Not verified yet/)).toBeTruthy();
  expect(sent.find((s) => s.call === "POST /api/players/me/contacts")?.body).toEqual({
    kind: "email",
    address: HOME,
  });
});

test("an address that cannot be mailed is kept, and says so", async () => {
  const { user, answers } = account({
    "GET /api/players/me/contacts": [200, { contacts: [] }],
    "POST /api/players/me/contacts": [201, {}],
    [`POST ${PATH}/verification`]: refusal("EMAIL_REFUSED"),
  });
  await user.type(await screen.findByLabelText("Add an address"), HOME);
  answers["GET /api/players/me/contacts"] = contacts({ verified: false });
  await user.click(screen.getByRole("button", { name: "Add" }));
  expect((await screen.findByRole("alert")).textContent).toContain("cannot send email");
  expect(await screen.findByRole("button", { name: "Send another link" })).toBeTruthy();
});

test("a verified address can be muted and removed", async () => {
  const { user, answers, sent } = account({
    "GET /api/players/me/contacts": contacts({ verified: true }),
    [`PATCH ${PATH}`]: [200, {}],
    [`DELETE ${PATH}`]: [204],
  });
  const games = await screen.findByRole<HTMLInputElement>("checkbox", {
    name: "Email me about games",
  });
  expect(games.checked).toBe(true);
  answers["GET /api/players/me/contacts"] = contacts({ verified: true, notify: false });
  await user.click(games);
  expect(games.checked).toBe(false);
  expect(sent.find((s) => s.call.startsWith("PATCH"))?.body).toEqual({ notify: false });

  answers["GET /api/players/me/contacts"] = [200, { contacts: [] }];
  await user.click(await screen.findByRole("button", { name: `Remove ${HOME}` }));
  await expect.poll(() => screen.queryByText(HOME)).toBeNull();
});

test("a link's token is not used until the button is pressed, signed in or not", async () => {
  const { sent } = serve({
    "GET /api/players/me": SIGNED_OUT,
    "POST /api/contacts/verify": [204],
  });
  const user = open("/verify-email#t0ken");
  const button = await screen.findByRole("button", { name: "Verify address" });
  expect(sent.some((s) => s.call.startsWith("POST"))).toBe(false);
  await user.click(button);
  expect(await screen.findByRole("heading", { name: "Address verified" })).toBeTruthy();
  expect(sent.at(-1)).toMatchObject({
    call: "POST /api/contacts/verify",
    body: { token: "t0ken" },
  });
});

test.each([
  ["/verify-email", "Verify address", "INVALID_VERIFICATION_TOKEN", "POST /api/contacts/verify"],
  [
    "/reset-password",
    "Change password",
    "INVALID_RESET_TOKEN",
    "POST /api/password-resets/confirm",
  ],
])("a used link to %s says so, and one with no token too", async (path, name, code, call) => {
  serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": [200, { games: [] }],
    [call]: [401, { error: { code, message: "no" } }],
  });
  const user = open(`${path}#used`);
  const button = await screen.findByRole("button", { name });
  const password = screen.queryByLabelText("New password");
  if (password) await user.type(password, "another-password");
  await user.click(button);
  expect((await screen.findByRole("alert")).textContent).toContain("already been used");
  // The refusal is about the link, not about who is signed in.
  expect(screen.getByRole("button", { name: "Sign out" })).toBeTruthy();
  open(path);
  expect(await screen.findByRole("heading", { name: "This link is incomplete" })).toBeTruthy();
});

test("a new password signs this browser out as well", async () => {
  const { sent } = serve({
    "GET /api/players/me": ALICE,
    "GET /api/players/me/games": [200, { games: [] }],
    "POST /api/password-resets/confirm": [204],
  });
  const user = open("/reset-password#t0ken");
  await user.type(await screen.findByLabelText("New password"), "another-password");
  await user.click(screen.getByRole("button", { name: "Change password" }));
  expect(await screen.findByRole("heading", { name: "Password changed" })).toBeTruthy();
  expect(within(screen.getByRole("banner")).queryByRole("button", { name: "Sign out" })).toBeNull();
  expect(sent.find((s) => s.call.endsWith("/confirm"))?.body).toEqual({
    token: "t0ken",
    new_password: "another-password",
  });
});

test("asking for a reset does not say whether there is such an account", async () => {
  serve({ "GET /api/players/me": SIGNED_OUT, "POST /api/password-resets": [202, null] });
  const user = open("/sign-in");
  await user.click(await screen.findByRole("link", { name: "Forgot your password?" }));
  await user.type(screen.getByLabelText("Username"), "alice");
  await user.click(screen.getByRole("button", { name: "Email me a link" }));
  expect((await screen.findByRole("status")).textContent).toMatch(/^If alice has a verified/);
});
