import { execFileSync } from "node:child_process";

import { E2E_DOMAIN } from "./helpers";

// Deletes what the tests created (orgs owned by e2e users, then the users),
// so local runs don't fill the dev database. Org deletion cascades to
// services, incidents, schedules...
export default function teardown() {
  const code = `
from apps.accounts.models import User
from apps.organizations.models import Organization
users = User.objects.filter(email__endswith="@${E2E_DOMAIN}")
Organization.objects.filter(memberships__user__in=users).distinct().delete()
print("e2e cleanup:", users.delete()[0], "rows")
`;
  try {
    execFileSync("uv", ["run", "python", "manage.py", "shell", "--verbosity", "0", "-c", code], {
      cwd: "../backend",
      stdio: "inherit",
    });
  } catch (error) {
    console.warn("e2e cleanup failed:", error);
  }
}
