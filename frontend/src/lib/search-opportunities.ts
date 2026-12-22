/** Local analysis of a Search Console Queries export, not a live integration. */
export const MAX_QUERY_FILE_BYTES = 1024 * 1024
const MAX_ROWS = 1000
const MAX_FIELD_LENGTH = 1024

type Metric = "query" | "clicks" | "impressions" | "ctr" | "position"

export interface SearchQuery {
  query: string
  clicks: number
  impressions: number
  /** Percentage calculated from the imported clicks and impressions. */
  ctr: number
  position: number
}

export type OpportunityKind = "snippet" | "near_top" | "content"

export interface SearchOpportunity extends SearchQuery {
  kind: OpportunityKind
}

type ImportErrorReason = "size" | "format" | "headers" | "rows" | "duplicate"

export class QueryImportError extends Error {
  readonly reason: ImportErrorReason

  constructor(reason: ImportErrorReason) {
    super(reason)
    this.reason = reason
  }
}

const headerAliases: Record<Metric, string[]> = {
  query: [
    "top queries",
    "queries",
    "query",
    "أهم طلبات البحث",
    "أهم الاستعلامات",
    "طلبات البحث",
    "طلب البحث",
    "الاستعلامات",
    "استعلامات البحث",
    "عبارات البحث",
  ],
  clicks: ["clicks", "النقرات", "عدد النقرات"],
  impressions: ["impressions", "مرات الظهور", "عدد مرات الظهور"],
  ctr: [
    "ctr",
    "click-through rate",
    "نسبة النقر إلى الظهور",
    "نسبة النقرات إلى مرات الظهور",
    "نسبة النقر إلى مرات الظهور",
  ],
  position: [
    "position",
    "average position",
    "الموضع",
    "متوسط الموضع",
    "متوسط موضع الظهور",
  ],
}

function normalizedHeader(value: string) {
  return value
    .replace(/[\u200e\u200f\u061c\u0640\u064b-\u065f]/gu, "")
    .trim()
    .replace(/\s+/gu, " ")
    .toLowerCase()
}

/** Strict bounded CSV parsing, including RFC 4180 escaped quotes and CRLF. */
function parseRows(source: string, delimiter: string): string[][] {
  const rows: string[][] = []
  let row: string[] = []
  let field = ""
  let quoted = false
  let closed = false
  const pushField = () => {
    if (row.length >= 5) throw new QueryImportError("format")
    row.push(field)
    field = ""
    closed = false
  }
  const pushRow = () => {
    pushField()
    if (row.length === 1 && row[0].trim() === "") {
      row = []
      return
    }
    if (row.length !== 5) throw new QueryImportError("format")
    if (rows.length >= MAX_ROWS + 1) throw new QueryImportError("rows")
    rows.push(row)
    row = []
  }

  for (let index = 0; index < source.length; index += 1) {
    const char = source[index]
    if (quoted) {
      if (char === '"') {
        if (source[index + 1] === '"') {
          field += '"'
          index += 1
        } else {
          quoted = false
          closed = true
        }
      } else {
        field += char
      }
    } else if (char === delimiter) {
      pushField()
    } else if (char === "\r" || char === "\n") {
      if (char === "\r" && source[index + 1] === "\n") index += 1
      pushRow()
    } else if (closed) {
      throw new QueryImportError("format")
    } else if (char === '"') {
      if (field !== "") throw new QueryImportError("format")
      quoted = true
    } else {
      field += char
    }
    if (field.length > MAX_FIELD_LENGTH) throw new QueryImportError("format")
  }
  if (quoted) throw new QueryImportError("format")
  if (row.length || field || closed) pushRow()
  return rows
}

function metricColumns(header: string[]): Record<Metric, number> | null {
  const normalized = header.map(normalizedHeader)
  const metrics: Metric[] = [
    "query",
    "clicks",
    "impressions",
    "ctr",
    "position",
  ]
  const columns = {} as Record<Metric, number>
  for (const metric of metrics) {
    const matching = normalized
      .map((name, index) => (headerAliases[metric].includes(name) ? index : -1))
      .filter((index) => index >= 0)
    if (matching.length !== 1) return null
    columns[metric] = matching[0]
  }
  return new Set(Object.values(columns)).size === 5 ? columns : null
}

function latinDigits(raw: string) {
  return raw
    .replace(/[٠-٩]/gu, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)))
    .replace(/[۰-۹]/gu, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
    .replace(/\u066b/gu, ".")
    .replace(/\u066a/gu, "%")
    .replace(/[\u200e\u200f\u061c]/gu, "")
    .trim()
}

function count(raw: string) {
  const value = latinDigits(raw)
  const normalized = /^\d{1,3}(?:[,٬ ]\d{3})+$/u.test(value)
    ? value.replace(/[,٬ ]/gu, "")
    : value
  if (!/^\d{1,12}$/u.test(normalized)) {
    throw new QueryImportError("format")
  }
  return Number(normalized)
}

function decimal(raw: string, max: number) {
  const value = latinDigits(raw).replace(",", ".")
  if (!/^\d{1,8}(?:\.\d{1,8})?$/u.test(value)) {
    throw new QueryImportError("format")
  }
  const parsed = Number(value)
  if (parsed > max) throw new QueryImportError("format")
  return parsed
}

function validateCtr(raw: string, calculated: number) {
  const value = latinDigits(raw)
  const explicitPercent = value.endsWith("%")
  const reported = decimal(
    explicitPercent ? value.slice(0, -1).trim() : value,
    100,
  )
  // Exports may round percentages or represent a fraction. Use the measured
  // ratio, never the ambiguous formatted value, for all opportunity rules.
  const matches = (percentage: number) =>
    Math.abs(percentage - calculated) <= 0.51
  if (
    !matches(reported) &&
    (explicitPercent || reported > 1 || !matches(reported * 100))
  ) {
    throw new QueryImportError("format")
  }
}

export function parseSearchQueries(contents: string): SearchQuery[] {
  if (!contents || contents.length > MAX_QUERY_FILE_BYTES) {
    throw new QueryImportError("size")
  }
  const source = contents.replace(/^\uFEFF/u, "")
  // Detect only the header first, so an invalid data row cannot cause a
  // fallback to another delimiter or silently change the imported dataset.
  const end = source.search(/[\r\n]/u)
  const first = end < 0 ? source : source.slice(0, end)
  let delimiter: string | undefined
  let columns: Record<Metric, number> | null = null
  for (const candidate of [",", ";", "\t"]) {
    try {
      const headers = parseRows(first, candidate)
      const match = headers[0] && metricColumns(headers[0])
      if (match) {
        delimiter = candidate
        columns = match
        break
      }
    } catch {
      // Other delimiters cannot parse a valid five-column Queries header.
    }
  }
  if (!delimiter || !columns) throw new QueryImportError("headers")
  const rows = parseRows(source, delimiter).slice(1)
  if (!rows.length) throw new QueryImportError("rows")
  const queries: SearchQuery[] = []
  const seen = new Set<string>()

  for (const row of rows) {
    const query = row[columns.query].trim()
    if (
      !query ||
      query.length > 512 ||
      [...query].some((char) => {
        const code = char.charCodeAt(0)
        return (
          code <= 31 ||
          code === 127 ||
          (code >= 0x202a && code <= 0x202e) ||
          (code >= 0x2066 && code <= 0x2069)
        )
      })
    ) {
      throw new QueryImportError("format")
    }
    const unique = query.normalize("NFC").toLowerCase()
    if (seen.has(unique)) throw new QueryImportError("duplicate")
    seen.add(unique)
    const clicks = count(row[columns.clicks])
    const impressions = count(row[columns.impressions])
    if (clicks > impressions) throw new QueryImportError("format")
    const ctr = impressions ? (clicks / impressions) * 100 : 0
    validateCtr(row[columns.ctr], ctr)
    const position = decimal(row[columns.position], 1_000_000)
    if (position > 0 && position < 1) throw new QueryImportError("format")
    queries.push({ query, clicks, impressions, ctr, position })
  }
  return queries
}

export function summarizeQueries(queries: SearchQuery[]) {
  let clicks = 0
  let impressions = 0
  for (const query of queries) {
    clicks += query.clicks
    impressions += query.impressions
  }
  return {
    clicks,
    impressions,
    ctr: impressions ? (clicks / impressions) * 100 : 0,
  }
}

/** Configurable in a later product phase; these are trial heuristics, not benchmarks. */
export function findSearchOpportunities(
  queries: SearchQuery[],
): SearchOpportunity[] {
  const opportunities: SearchOpportunity[] = []
  for (const query of queries) {
    if (query.impressions < 20 || query.position < 1) continue
    const kind: OpportunityKind | null =
      query.position <= 10 && query.ctr < 2
        ? "snippet"
        : query.position >= 4 && query.position <= 20
          ? "near_top"
          : query.position > 20
            ? "content"
            : null
    if (kind) opportunities.push({ ...query, kind })
  }
  return opportunities.sort(
    (a, b) =>
      b.impressions - a.impressions ||
      a.position - b.position ||
      a.query.localeCompare(b.query),
  )
}
