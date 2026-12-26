import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";

test.use({ reducedMotion: "reduce" });

async function expectNoA11yViolations(page: Page) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  expect(results.violations).toEqual([]);
}

test("welcome page has no WCAG 2.1 A/AA violations", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expectNoA11yViolations(page);
});

test("login page has no WCAG 2.1 A/AA violations", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  await expectNoA11yViolations(page);
});

test("register page has no WCAG 2.1 A/AA violations", async ({ page }) => {
  await page.goto("/register");
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
  await expectNoA11yViolations(page);
});

test("browse page and card modal have no WCAG 2.1 A/AA violations", async ({ page }) => {
  await page.goto("/browse");
  await expect(page.getByRole("heading", { name: "Browse cards" })).toBeVisible();
  await expect(page.locator("article", { hasText: "Alpha Stag" })).toBeVisible();
  await expectNoA11yViolations(page);

  await page.getByRole("button", { name: "View Alpha Stag" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expectNoA11yViolations(page);
});

test("collection page has no WCAG 2.1 A/AA violations", async ({ page }) => {
  const email = `a11y-${Date.now()}@example.com`;
  await page.goto("/register");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("Portfolio-demo-123!");
  await page.getByLabel("Confirm password").fill("Portfolio-demo-123!");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/browse$/);

  const alphaTile = page.locator("article", { hasText: "Alpha Stag" });
  await expect(alphaTile).toBeVisible();
  await alphaTile.getByRole("button", { name: "Have" }).click();
  await expect(alphaTile.getByRole("button", { name: "Have" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );

  await page.getByRole("link", { name: "My collection" }).click();
  await expect(page.getByRole("heading", { name: "My collection" })).toBeVisible();
  await expect(
    page.getByRole("progressbar", { name: "en base1 collection progress" }),
  ).toBeVisible();
  await expectNoA11yViolations(page);
});
