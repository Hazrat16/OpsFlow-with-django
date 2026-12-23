import { redirect } from "next/navigation";

// The app starts at the org list; the proxy sends visitors to /login first.
export default function Home() {
  redirect("/orgs");
}
