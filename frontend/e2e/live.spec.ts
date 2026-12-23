import { expect, test } from "@playwright/test";

import { addMember, ownerWithService, register, uniqueEmail } from "./helpers";

test("a new incident appears in another open tab without reloading", async ({ browser }) => {
  const owner = await browser.newContext();
  const page = await owner.newPage();
  const { slug } = await ownerWithService(page);

  const watcher = await owner.newPage(); // same session, second tab
  await watcher.goto(`/orgs/${slug}/incidents`);
  await expect(watcher.getByRole("status").filter({ hasText: "Live" })).toBeVisible();
  await expect(watcher.getByText("Nothing is open right now.")).toBeVisible();

  await page.goto(`/orgs/${slug}/incidents/new`);
  await page.getByLabel("Title").fill("Database CPU at 100%");
  await page.getByRole("button", { name: "Create incident" }).click();
  await expect(page).toHaveURL(/\/incidents\/1$/);

  // No reload on the watcher: the WebSocket event triggers a re-render.
  await expect(watcher.getByRole("link", { name: "Database CPU at 100%" })).toBeVisible();

  // And a change on the detail page shows up in the list.
  await page.getByRole("button", { name: "Acknowledge" }).click();
  await expect(watcher.getByRole("row", { name: /Database CPU at 100%/ }).getByText("acknowledged")).toBeVisible();
  await owner.close();
});

test("a viewer sees no write controls, and is sent away when removed", async ({ browser }) => {
  const ownerCtx = await browser.newContext();
  const ownerPage = await ownerCtx.newPage();
  const { slug } = await ownerWithService(ownerPage);

  const viewerCtx = await browser.newContext();
  const viewer = await viewerCtx.newPage();
  const viewerEmail = uniqueEmail("viewer");
  await register(viewer, viewerEmail);
  await expect(viewer).toHaveURL(/\/orgs$/);
  addMember(slug, viewerEmail, "viewer");

  await viewer.goto(`/orgs/${slug}/incidents`);
  await expect(viewer.getByRole("heading", { name: "Incidents" })).toBeVisible();
  await expect(viewer.getByRole("link", { name: "New incident" })).toHaveCount(0);
  await expect(viewer.getByRole("status").filter({ hasText: "Live" })).toBeVisible();

  // The owner removes the viewer; the viewer's open socket is closed with
  // 4403 and the page leaves the org.
  await ownerPage.goto(`/orgs/${slug}/members`);
  ownerPage.once("dialog", (d) => d.accept());
  await ownerPage.getByRole("listitem").filter({ hasText: viewerEmail }).getByRole("button", { name: "Remove" }).click();
  await expect(ownerPage.getByText(viewerEmail)).toHaveCount(0);

  await expect(viewer).toHaveURL(/\/orgs$/);
  await expect(viewer.getByText("You're not in an organization yet.")).toBeVisible();
  await viewer.goto(`/orgs/${slug}/incidents`);
  await expect(viewer.getByRole("heading", { name: "Not found" })).toBeVisible();
  await ownerCtx.close();
  await viewerCtx.close();
});
