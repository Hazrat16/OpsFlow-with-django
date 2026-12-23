import { execFileSync } from "node:child_process";

import { expect, type Page } from "@playwright/test";

// Every e2e user is on this domain; teardown.ts deletes them afterwards.
export const E2E_DOMAIN = "e2e.opsflow.test";
export const PASSWORD = "e2e-long-passphrase-9";

export function uniqueEmail(prefix: string) {
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@${E2E_DOMAIN}`;
}

export async function register(page: Page, email: string, next?: string) {
  await page.goto(next ? `/register?next=${encodeURIComponent(next)}` : "/register");
  await page.getByLabel("First name").fill("Test");
  await page.getByLabel("Last name").fill(email.split("@")[0].split("-")[0]);
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
}

export async function login(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

/** Registers a user who owns a fresh org with one service; returns the slug. */
export async function ownerWithService(page: Page, prefix = "owner") {
  const email = uniqueEmail(prefix);
  await register(page, email);
  await expect(page).toHaveURL(/\/orgs$/);
  const orgName = `E2E ${Math.random().toString(36).slice(2, 8)}`;
  await page.getByLabel("Name").fill(orgName);
  await page.getByRole("button", { name: "Create" }).click();
  await expect(page).toHaveURL(/\/orgs\/[^/]+\/incidents$/);
  const slug = new URL(page.url()).pathname.split("/")[2];

  await page.goto(`/orgs/${slug}/services/new`);
  await page.getByLabel("Name").fill("Payments API");
  await page.getByRole("button", { name: "Create service" }).click();
  await expect(page.getByText("Payments API")).toBeVisible();
  return { email, slug, orgName };
}

/**
 * Makes an existing user a member of an org directly in Django. Invitations
 * deliver their token only by email, which a browser test can't read; the
 * invitation flow itself is covered by the backend's tests.
 */
export function addMember(slug: string, email: string, role: "viewer" | "responder" | "admin") {
  const code = `
from apps.accounts.models import User
from apps.organizations.models import Membership, Organization
Membership.objects.create(organization=Organization.objects.get(slug="${slug}"), user=User.objects.get(email="${email}"), role="${role}")
`;
  execFileSync("uv", ["run", "python", "manage.py", "shell", "--verbosity", "0", "-c", code], { cwd: "../backend" });
}
