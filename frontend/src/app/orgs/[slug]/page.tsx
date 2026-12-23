import { redirect } from "next/navigation";

export default async function OrgHome({ params }: PageProps<"/orgs/[slug]">) {
  const { slug } = await params;
  redirect(`/orgs/${slug}/incidents`);
}
