import { expect, test } from "@playwright/test";

import { ownerWithService } from "./helpers";

test("report, acknowledge, comment on and resolve an incident", async ({ page }) => {
  const { slug } = await ownerWithService(page);

  await page.goto(`/orgs/${slug}/incidents`);
  await page.getByRole("link", { name: "New incident" }).click();
  await page.getByLabel("Title").fill("Checkout returns 500s");
  await page.getByLabel("Severity").selectOption("sev1");
  await page.getByLabel("Description").fill("Since the 14:00 deploy.");
  await page.getByRole("button", { name: "Create incident" }).click();

  await expect(page).toHaveURL(new RegExp(`/orgs/${slug}/incidents/1$`));
  await expect(page.getByRole("heading", { name: /Checkout returns 500s/ })).toBeVisible();
  await expect(page.getByText("Triggered", { exact: true }).first()).toBeVisible();

  await page.getByRole("button", { name: "Acknowledge" }).click();
  await expect(page.getByRole("button", { name: "Acknowledge" })).toBeHidden();
  await expect(page.getByLabel("Activity")).toContainText("acknowledged");

  await page.getByLabel("Add a comment").fill("Rolled back the deploy.");
  await page.getByRole("button", { name: "Comment" }).click();
  await expect(page.getByLabel("Activity")).toContainText("Rolled back the deploy.");
  await expect(page.getByLabel("Add a comment")).toHaveValue("");

  await page.getByRole("button", { name: "Resolve" }).click();
  await expect(page.getByLabel("Activity")).toContainText("resolved");
  await expect(page.getByRole("button", { name: "Resolve" })).toBeHidden();

  // The default list shows open incidents only; "All" includes it.
  await page.goto(`/orgs/${slug}/incidents`);
  await expect(page.getByText("Nothing is open right now.")).toBeVisible();
  await page.goto(`/orgs/${slug}/incidents?status=all`);
  await expect(page.getByRole("link", { name: "Checkout returns 500s" })).toBeVisible();
});

test("protected pages send visitors to sign in and back", async ({ page }) => {
  await page.goto("/orgs/anything/incidents?status=all");
  await expect(page).toHaveURL(/\/login\?next=%2Forgs%2Fanything%2Fincidents%3Fstatus%3Dall/);
});
