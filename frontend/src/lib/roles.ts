import type { Role } from "@/lib/api/types";

// Mirrors Django's hierarchy (backend/apps/organizations: owner > admin >
// responder > viewer). Used only to hide controls a user can't use; Django
// enforces the same rules on every request.
const RANK: Record<Role, number> = { viewer: 0, responder: 1, admin: 2, owner: 3 };

export function atLeast(role: Role, minimum: Role) {
  return RANK[role] >= RANK[minimum];
}
