// Short names for the generated OpenAPI types (npm run api:schema regenerates
// schema.d.ts from Django; a backend change then breaks the build here).
import type { components } from "./schema";

type S = components["schemas"];

export type Me = S["Me"];
export type OrgMembership = S["MembershipSummary"];
export type Role = S["MembershipRoleEnum"];
export type Organization = S["Organization"];
export type Member = S["Membership"];
export type MemberUser = S["MemberUser"];
export type Invitation = S["Invitation"];
export type InvitationRole = S["InvitationRoleEnum"];
export type Service = S["Service"];
export type Incident = S["Incident"];
export type IncidentStatus = S["IncidentStatusEnum"];
export type Severity = S["IncidentSeverityEnum"];
export type IncidentEvent = S["IncidentEvent"];
export type IncidentEventKind = S["IncidentEventKindEnum"];
export type Comment = S["Comment"];
export type AnalyticsSummary = S["AnalyticsSummary"];
export type Schedule = S["Schedule"];
export type ScheduleOverride = S["ScheduleOverride"];
export type OnCall = S["OnCall"];
export type EscalationPolicy = S["EscalationPolicy"];
export type EscalationRule = S["EscalationRule"];
export type Notification = S["Notification"];
export type WebSocketTicket = S["WebSocketTicket"];

export const SEVERITIES: Severity[] = ["sev1", "sev2", "sev3", "sev4"];
export const STATUSES: IncidentStatus[] = ["triggered", "acknowledged", "resolved"];
