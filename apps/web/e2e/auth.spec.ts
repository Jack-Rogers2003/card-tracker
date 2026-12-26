import { expect, test } from "@playwright/test";

test("registers, tracks have/want cards across reload, and displays set progress", async ({
  page,
}) => {
  const email = `portfolio-${Date.now()}@example.com`;
  await page.goto("/register");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("Portfolio-demo-123!");
  await page.getByLabel("Confirm password").fill("Portfolio-demo-123!");
  const registerResponsePromise = page.waitForResponse((response) =>
    response.url().endsWith("/auth/register"),
  );
  await page.getByRole("button", { name: "Create account" }).click();
  const registerResponse = await registerResponsePromise;
  expect(registerResponse.url()).toBe("http://127.0.0.1:8000/auth/register");
  expect(registerResponse.status()).toBe(201);
  expect(registerResponse.headers()["access-control-allow-origin"]).toBe("http://127.0.0.1:4173");
  expect(registerResponse.headers()["access-control-allow-credentials"]).toBe("true");
  const cookies = await page.context().cookies();
  expect(cookies.some((cookie) => cookie.name === "refresh_token")).toBe(true);

  await expect(page).toHaveURL(/\/browse$/);
  await expect(page.getByRole("heading", { name: "Browse cards" })).toBeVisible();

  const alphaTile = page.locator("article", { hasText: "Alpha Stag" });
  const beaconTile = page.locator("article", { hasText: "Beacon Moth" });
  await expect(alphaTile).toBeVisible();
  await expect(beaconTile).toBeVisible();

  const havePutPromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/collection/en%3Abase1-1") && response.request().method() === "PUT",
  );
  await alphaTile.getByRole("button", { name: "Have" }).click();
  expect((await havePutPromise).status()).toBe(204);

  const wantPutPromise = page.waitForResponse(
    (response) =>
      response.url().endsWith("/collection/en%3Abase1-2") && response.request().method() === "PUT",
  );
  await beaconTile.getByRole("button", { name: "Want" }).click();
  expect((await wantPutPromise).status()).toBe(204);

  const refreshResponsePromise = page.waitForResponse((response) =>
    response.url().endsWith("/auth/refresh"),
  );
  await page.reload();
  expect((await refreshResponsePromise).status()).toBe(200);

  await expect(alphaTile.getByRole("button", { name: "Have", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
  await expect(beaconTile.getByRole("button", { name: "Want", exact: true })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  await page.getByRole("link", { name: "My collection" }).click();
  await expect(page.getByRole("heading", { name: "My collection" })).toBeVisible();
  await expect(
    page.getByRole("progressbar", { name: "en base1 collection progress" }),
  ).toHaveAttribute("aria-valuenow", "1");
  await expect(page.getByText("1 / 3 owned")).toBeVisible();
  await expect(page.getByText("1 wanted · 33% collected")).toBeVisible();
  await expect(page.locator("article", { hasText: "Alpha Stag" })).toBeVisible();

  await page.getByRole("tab", { name: /Wishlist/ }).click();
  await expect(page.locator("article", { hasText: "Beacon Moth" })).toBeVisible();
});
