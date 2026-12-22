/** Categorize only recorded evidence from successful HTML pages. */
import type { AuditResultsPublic } from "@/client"

export const geoCategories = {
  discovery: [
    "robots_noindex",
    "geo_googlebot_noindex",
    "geo_snippet_blocked",
    "geo_data_nosnippet",
    "canonical_out_of_scope",
    "canonical_mismatch",
  ],
  clarity: ["title_missing", "meta_description_missing", "h1_missing"],
  product: [
    "json_ld_invalid",
    "json_ld_unchecked",
    "geo_product_name_review",
    "geo_product_description_review",
  ],
} as const

export type GeoCategory = keyof typeof geoCategories

export function deriveGeoReadiness(report: AuditResultsPublic) {
  const eligible = new Set(
    report.pages
      .filter(
        (page) =>
          page.status_code === 200 &&
          !page.error_type &&
          ["text/html", "application/xhtml+xml"].includes(
            page.content_type?.split(";")[0].trim().toLowerCase() ?? "",
          ),
      )
      .map((page) => page.url),
  )
  const categoryNames = Object.keys(geoCategories) as GeoCategory[]
  const codes = new Set<string>()
  for (const category of categoryNames) {
    for (const code of geoCategories[category]) codes.add(code)
  }
  const findings = report.findings.filter(
    (finding) => eligible.has(finding.url) && codes.has(finding.code),
  )
  const categories = categoryNames.map((key) => {
    const matched = findings.filter((finding) =>
      (geoCategories[key] as readonly string[]).includes(finding.code),
    )
    return {
      key,
      count: matched.length,
      pages: new Set(matched.map((finding) => finding.url)).size,
    }
  })
  return {
    inspectedPages: eligible.size,
    affectedPages: new Set(findings.map((finding) => finding.url)).size,
    findings,
    categories,
  }
}
