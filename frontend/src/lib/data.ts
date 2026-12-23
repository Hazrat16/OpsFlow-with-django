import "server-only";

import { cache } from "react";

import { api, read } from "@/lib/api/server";

// Lists used to fill selects (assignee, rotation, policy targets). One page
// of 100 covers the organizations this is built for; past that, the select
// would need a search box.

export const listMembers = cache(async (slug: string) => {
  const page = await read(
    (await api()).GET("/api/v1/orgs/{org_slug}/members/", {
      params: { path: { org_slug: slug }, query: { page_size: 100 } },
    }),
  );
  return page.results;
});

export const listServices = cache(async (slug: string) => {
  const page = await read(
    (await api()).GET("/api/v1/orgs/{org_slug}/services/", {
      params: { path: { org_slug: slug }, query: { page_size: 100, ordering: "name" } },
    }),
  );
  return page.results;
});

export const listSchedules = cache(async (slug: string) => {
  const page = await read(
    (await api()).GET("/api/v1/orgs/{org_slug}/schedules/", {
      params: { path: { org_slug: slug }, query: { page_size: 100 } },
    }),
  );
  return page.results;
});

export const listPolicies = cache(async (slug: string) => {
  const page = await read(
    (await api()).GET("/api/v1/orgs/{org_slug}/escalation-policies/", {
      params: { path: { org_slug: slug }, query: { page_size: 100 } },
    }),
  );
  return page.results;
});
