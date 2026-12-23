import { logout } from "@/app/(auth)/actions";

export function UserMenu({ email }: { email: string }) {
  return (
    <form action={logout} className="flex items-center gap-3 text-sm">
      <span className="truncate text-slate-600" title={email}>
        {email}
      </span>
      <button type="submit" className="font-medium text-slate-700 hover:text-slate-900">
        Sign out
      </button>
    </form>
  );
}
