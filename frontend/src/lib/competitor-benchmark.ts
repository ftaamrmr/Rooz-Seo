/** Local comparison of measured Lighthouse navigation reports. No network I/O. */
export const MAX_LIGHTHOUSE_FILE_BYTES = 5 * 1024 * 1024

export const metricKeys = [
  "performance",
  "seo",
  "largest-contentful-paint",
  "first-contentful-paint",
  "total-blocking-time",
  "cumulative-layout-shift",
] as const

export const reviewKeys = [
  "document-title",
  "meta-description",
  "http-status-code",
  "is-crawlable",
  "robots-txt",
  "canonical",
  "image-alt",
  "link-text",
  "crawlable-anchors",
  "viewport",
] as const

export type MetricKey = (typeof metricKeys)[number]
export type ReviewKey = (typeof reviewKeys)[number]

export type BenchmarkReport = {
  host: string
  path: string
  version: string
  collectedAt: string
  device: "mobile" | "desktop"
  source: "lighthouse" | "pagespeed"
  conditions: string | null
  warningCount: number | null
  metrics: Partial<Record<MetricKey, number>>
  reviews: Partial<Record<ReviewKey, "pass" | "review">>
}

type ErrorReason = "size" | "format" | "domain" | "same" | "runtime"

export class BenchmarkImportError extends Error {
  readonly reason: ErrorReason

  constructor(reason: ErrorReason) {
    super(reason)
    this.reason = reason
  }
}

function object(value: unknown): Record<string, unknown> | null {
  if (value !== null && typeof value === "object" && !Array.isArray(value)) {
    return value as Record<string, unknown>
  }
  return null
}

function finite(value: unknown, max: number): number | null {
  return typeof value === "number" &&
    Number.isFinite(value) &&
    value >= 0 &&
    value <= max
    ? value
    : null
}

function publicUrl(raw: unknown): URL {
  if (typeof raw !== "string" || raw.length > 2048) {
    throw new BenchmarkImportError("domain")
  }
  try {
    const url = new URL(raw)
    const hostname = url.hostname.toLowerCase()
    // This is a local format/provenance check, not DNS or ownership verification.
    // Never open the URL, follow a redirect, or send it to a provider.
    if (
      !["https:", "http:"].includes(url.protocol) ||
      url.username ||
      url.password ||
      url.port ||
      url.search ||
      url.hash ||
      !/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}$/u.test(
        hostname,
      ) ||
      /\.(?:local|internal|localhost|test|invalid)$/u.test(hostname)
    ) {
      throw new BenchmarkImportError("domain")
    }
    return url
  } catch {
    throw new BenchmarkImportError("domain")
  }
}

function baseHost(host: string): string {
  return host.toLowerCase().replace(/^www\./u, "")
}

function exactNumberMap(
  record: Record<string, unknown> | null,
  keys: readonly string[],
): number[] | null {
  if (!record) return null
  const values: number[] = []
  for (const key of keys) {
    const value = finite(record[key], 1_000_000)
    if (value === null) return null
    values.push(value)
  }
  return values
}

/** Compare only known test profiles. Missing environment details stay unknown. */
function conditions(settings: Record<string, unknown>): string | null {
  const method = settings.throttlingMethod
  if (method !== "simulate" && method !== "devtools") return null
  const throttle = object(settings.throttling)
  const screen = object(settings.screenEmulation)
  const throttleKeys =
    method === "simulate"
      ? ["rttMs", "throughputKbps", "cpuSlowdownMultiplier"]
      : [
          "requestLatencyMs",
          "downloadThroughputKbps",
          "uploadThroughputKbps",
          "cpuSlowdownMultiplier",
        ]
  const throttleValues = exactNumberMap(throttle, throttleKeys)
  const screenValues = exactNumberMap(screen, [
    "width",
    "height",
    "deviceScaleFactor",
  ])
  if (
    screen?.disabled !== false ||
    typeof screen.mobile !== "boolean" ||
    !screenValues ||
    !throttleValues ||
    screenValues.some((value) => value <= 0) ||
    throttleValues.some((value) => value <= 0)
  ) {
    return null
  }
  return JSON.stringify([method, throttleValues, screenValues, screen.mobile])
}

const metricUnits: Partial<Record<MetricKey, "millisecond" | "unitless">> = {
  "largest-contentful-paint": "millisecond",
  "first-contentful-paint": "millisecond",
  "total-blocking-time": "millisecond",
  "cumulative-layout-shift": "unitless",
}

export function parseBenchmarkReport(
  text: string,
  expectedStoreDomain: string,
  role: "store" | "competitor",
): BenchmarkReport {
  if (!text || text.length > MAX_LIGHTHOUSE_FILE_BYTES) {
    throw new BenchmarkImportError("size")
  }
  let root: Record<string, unknown> | null
  try {
    root = object(JSON.parse(text.replace(/^\uFEFF/u, "")))
  } catch {
    throw new BenchmarkImportError("format")
  }
  if (!root) throw new BenchmarkImportError("format")
  const wrapped = "lighthouseResult" in root
  const report = wrapped ? object(root.lighthouseResult) : root
  if (!report) throw new BenchmarkImportError("format")
  if (report.runtimeError) throw new BenchmarkImportError("runtime")
  // Navigation reports only; do not compare timespan/snapshot runs.
  const settings = object(report.configSettings)
  const version = report.lighthouseVersion
  const collectedAt = report.fetchTime
  if (
    !settings ||
    (settings.gatherMode !== undefined &&
      settings.gatherMode !== "navigation") ||
    typeof version !== "string" ||
    !/^\d{1,3}\.\d{1,3}\.\d{1,3}(?:-[a-z0-9.-]{1,32})?$/iu.test(version) ||
    typeof collectedAt !== "string" ||
    !/^\d{4}-\d{2}-\d{2}T/u.test(collectedAt) ||
    collectedAt.length > 40 ||
    !Number.isFinite(Date.parse(collectedAt))
  ) {
    throw new BenchmarkImportError("format")
  }
  const device = settings.formFactor ?? settings.emulatedFormFactor
  if (device !== "mobile" && device !== "desktop") {
    throw new BenchmarkImportError("format")
  }
  const requested = publicUrl(report.requestedUrl)
  const final = publicUrl(report.finalDisplayedUrl ?? report.finalUrl)
  const storeHost = expectedStoreDomain.toLowerCase()
  if (baseHost(requested.hostname) !== baseHost(final.hostname)) {
    throw new BenchmarkImportError("domain")
  }
  if (role === "store" && baseHost(final.hostname) !== baseHost(storeHost)) {
    throw new BenchmarkImportError("domain")
  }
  if (
    role === "competitor" &&
    baseHost(final.hostname) === baseHost(storeHost)
  ) {
    throw new BenchmarkImportError("same")
  }
  const categories = object(report.categories)
  const audits = object(report.audits)
  if (!categories || !audits) throw new BenchmarkImportError("format")
  const metrics: BenchmarkReport["metrics"] = {}
  for (const key of ["performance", "seo"] as const) {
    const value = finite(object(categories[key])?.score, 1)
    if (value !== null) metrics[key] = Math.round(value * 100)
  }
  for (const key of metricKeys) {
    const unit = metricUnits[key]
    if (!unit) continue
    const audit = object(audits[key])
    if (audit?.scoreDisplayMode !== "numeric" || audit.numericUnit !== unit)
      continue
    const value = finite(
      audit.numericValue,
      unit === "unitless" ? 100 : 600_000,
    )
    if (value !== null) metrics[key] = value
  }
  const reviews: BenchmarkReport["reviews"] = {}
  for (const key of reviewKeys) {
    const audit = object(audits[key])
    if (audit?.scoreDisplayMode !== "binary" || finite(audit.score, 1) === null)
      continue
    // A partial numeric value in an allegedly binary audit is not a pass.
    if (audit.score === 0 || audit.score === 1) {
      reviews[key] = audit.score === 1 ? "pass" : "review"
    }
  }
  if (!Object.keys(metrics).length && !Object.keys(reviews).length) {
    throw new BenchmarkImportError("format")
  }
  return {
    host: final.hostname,
    path: final.pathname,
    version,
    collectedAt: new Date(collectedAt).toISOString(),
    device,
    source: wrapped ? "pagespeed" : "lighthouse",
    conditions: conditions(settings),
    warningCount: Array.isArray(report.runWarnings)
      ? report.runWarnings.length
      : null,
    metrics,
    reviews,
  }
}

export function benchmarkComparison(
  store: BenchmarkReport,
  competitor: BenchmarkReport,
) {
  const sameVersionDevice =
    store.device === competitor.device &&
    store.version === competitor.version &&
    store.source === competitor.source &&
    store.warningCount === 0 &&
    competitor.warningCount === 0
  const withinWeek =
    Math.abs(
      Date.parse(store.collectedAt) - Date.parse(competitor.collectedAt),
    ) <=
    7 * 24 * 60 * 60 * 1000
  const comparable =
    sameVersionDevice &&
    withinWeek &&
    store.conditions !== null &&
    store.conditions === competitor.conditions
  const metrics = metricKeys.flatMap((key) => {
    const own = store.metrics[key]
    const other = competitor.metrics[key]
    return own === undefined && other === undefined ? [] : [{ key, own, other }]
  })
  const opportunities = reviewKeys
    .filter((key) => store.reviews[key] === "review")
    .map((key) => ({
      key,
      observedGap:
        sameVersionDevice && withinWeek && competitor.reviews[key] === "pass",
    }))
    .sort((a, b) => Number(b.observedGap) - Number(a.observedGap))

  return { comparable, metrics, opportunities }
}
