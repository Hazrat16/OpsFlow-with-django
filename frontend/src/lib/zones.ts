import "server-only";

/** IANA zones for selects; Django validates the value with zoneinfo. */
export function timeZones(): string[] {
  const zones = Intl.supportedValuesOf("timeZone");
  return zones.includes("UTC") ? zones : ["UTC", ...zones];
}
