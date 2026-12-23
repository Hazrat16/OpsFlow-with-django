import type { MemberUser } from "@/lib/api/types";

export function displayName(user: MemberUser | null | undefined) {
  if (!user) return "—";
  const full = `${user.first_name} ${user.last_name}`.trim();
  return full || user.email;
}
