import { expect, test } from "@playwright/test";

import { ownerWithService } from "./helpers";

test("set up on-call: schedule, escalation policy, linked service", async ({ page }) => {
  const { slug } = await ownerWithService(page);

  // A weekly schedule with the owner in rotation.
  await page.goto(`/orgs/${slug}/schedules/new`);
  await page.getByLabel("Name", { exact: true }).fill("Primary on-call");
  await page.getByLabel("Time zone").selectOption("Europe/Berlin");
  await page.getByLabel("Add to rotation").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Create schedule" }).click();
  await expect(page.getByRole("heading", { name: "Primary on-call" })).toBeVisible();
  await expect(page.getByText(/^Now: Test owner/)).toBeVisible();

  // An escalation policy that pages whoever is on call, then repeats.
  await page.goto(`/orgs/${slug}/escalation-policies/new`);
  await page.getByLabel("Name", { exact: true }).fill("Payments escalation");
  await page.getByLabel("Level 1").getByLabel("then wait (minutes)").fill("5");
  await page.getByRole("button", { name: "Add level" }).click();
  // Over 24 h: the browser refuses before anything is sent (Django would too).
  const delay2 = page.getByLabel("Level 2").getByLabel("then wait (minutes)");
  await delay2.fill("2000");
  await page.getByRole("button", { name: "Create policy" }).click();
  expect(await delay2.evaluate((el: HTMLInputElement) => el.validity.rangeOverflow)).toBe(true);
  await expect(page).toHaveURL(/\/new$/);
  await delay2.fill("30");
  await page.getByLabel("Repeat the whole policy").fill("2");
  await page.getByRole("button", { name: "Create policy" }).click();
  await expect(page).toHaveURL(new RegExp(`/orgs/${slug}/escalation-policies$`));
  await expect(page.getByText("1. on call in Primary on-call, then 5 min")).toBeVisible();
  await expect(page.getByText("Repeats 2×.")).toBeVisible();

  // Link it to the service.
  await page.goto(`/orgs/${slug}/services`);
  await expect(page.getByText("No escalation policy: nobody is paged")).toBeVisible();
  await page.getByRole("link", { name: "Payments API" }).click();
  await page.getByLabel("Escalation policy").selectOption({ label: "Payments escalation" });
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(new RegExp(`/orgs/${slug}/services$`));
  await expect(page.getByText("Payments escalation")).toBeVisible();

  // The schedule can't be deleted while the policy uses it (Django's 409).
  await page.goto(`/orgs/${slug}/schedules`);
  await page.getByRole("link", { name: "Primary on-call" }).click();
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Delete schedule" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toHaveText("An escalation policy uses this schedule.");
});

test("analytics and inbox render for a new org", async ({ page }) => {
  const { slug } = await ownerWithService(page);
  await page.goto(`/orgs/${slug}/incidents/new`);
  await page.getByLabel("Title").fill("Latency spike");
  await page.getByRole("button", { name: "Create incident" }).click();
  await expect(page).toHaveURL(/\/incidents\/1$/);

  await page.goto(`/orgs/${slug}/analytics`);
  await expect(page).toHaveURL(/tz=/); // the browser's zone was added
  await expect(page.getByRole("main").getByText("Incidents", { exact: true }).locator("..")).toContainText("1");
  await expect(page.getByRole("img", { name: "Incidents per day, chart" })).toBeVisible();
  await page.getByText("Show as table").click();
  await expect(page.getByRole("cell", { name: "1", exact: true })).toBeVisible();

  await page.goto(`/orgs/${slug}/notifications`);
  await expect(page.getByText("Nothing unread.")).toBeVisible();
});
