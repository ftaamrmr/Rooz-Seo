import { ArrowDownToLine, Search, Upload } from "lucide-react"
import { useId, useState } from "react"
import { useLanguage } from "@/components/LanguageProvider"
import type { StoreSummary } from "@/lib/api"
import { downloadCsv } from "@/lib/csv-export"
import {
  findSearchOpportunities,
  MAX_QUERY_FILE_BYTES,
  parseSearchQueries,
  QueryImportError,
  type SearchQuery,
  summarizeQueries,
} from "@/lib/search-opportunities"

const copy = {
  ar: {
    heading: "فرص الظهور في Google",
    intro:
      "اكتشف عبارات البحث التي تستحق تحسينًا، استنادًا إلى تقرير متجرك الفعلي.",
    privacy: "يُحلَّل الملف على جهازك فقط؛ لا يُرفع إلى خوادم Rooz SEO ولا يُحفظ.",
    guide: "طريقة تنزيل التقرير",
    steps:
      "في Google Search Console: اختر موقع متجرك، الأداء ← نتائج البحث ← تصدير CSV. فك ضغط الملف واختر ملف طلبات البحث (Queries.csv) فقط.",
    console: "فتح Google Search Console",
    instructions: "تعليمات Google الرسمية",
    confirm:
      "أؤكد أن هذا التقرير يخص المتجر المحدد. لا يتحقق Rooz SEO من مصدر الملف.",
    choose: "اختر ملف طلبات البحث CSV",
    bounds: "UTF-8، حتى 1 ميجابايت و1000 صف. العربية والإنجليزية.",
    loading: "جارٍ قراءة التقرير...",
    clear: "إزالة التقرير",
    ready: "تم تحليل التقرير المستورد",
    rows: "عبارات البحث",
    clicks: "النقرات",
    impressions: "مرات الظهور",
    ctr: "نسبة النقر",
    position: "متوسط الموضع",
    opportunity: "الفرصة",
    action: "ما الذي تفعله؟",
    query: "عبارة البحث",
    results: "أولويات التحسين",
    all: "جميع الفرص",
    filter: "نوع الفرصة",
    noResults: "لم تظهر فرص توافق القواعد الحالية في هذه العينة.",
    show: "عرض",
    from: "من",
    more: "عرض المزيد",
    download: "تنزيل خطة فرص البحث",
    localNote:
      "الأرقام تخص صفوف الملف فقط، وليست إجمالي المتجر. فترة التقرير والفلاتر حسب اختيارك في Google؛ لا يتحقق منها التطبيق.",
    methodology: "قواعد تحديد الفرص",
    rules:
      "20 ظهورًا على الأقل؛ موضع 1–10 ونسبة نقر أقل من 2% لمراجعة المقتطف، موضع 4–20 لتحسين صفحة موجودة، وأكثر من 20 لدراسة المحتوى. تُرتّب الفرص حسب مرات الظهور. هذه معايير إرشادية وليست معيار Google أو ضمانًا للترتيب.",
    kinds: {
      snippet: "تحسين المقتطف",
      near_top: "فرصة تحسين الترتيب",
      content: "فرصة محتوى",
    },
    actions: {
      snippet:
        "راجع الصفحة التي ظهرت لهذه العبارة في Search Console وحسّن العنوان والوصف ليتوافقا مع قصد البحث.",
      near_top:
        "حدّد الصفحة المناسبة لهذه العبارة، وحسّن محتواها وروابطها الداخلية.",
      content:
        "تحقق من صلة العبارة بمنتجاتك، ثم حسّن صفحة موجودة أو اكتب محتوى مفيدًا إذا كانت ذات صلة.",
    },
    errors: {
      size: "الملف فارغ أو يتجاوز الحد المسموح.",
      format:
        "بعض قيم التقرير غير صالحة أو لا تتوافق مع الأعمدة. أعد التصدير بصيغة CSV.",
      headers:
        "اختر ملف طلبات البحث، وليس الصفحات أو الرسم البياني أو ملف ZIP.",
      rows: "يجب أن يحتوي التقرير على 1–1000 عبارة بحث.",
      duplicate:
        "يحتوي التقرير على عبارات مكررة؛ صدّر جدول طلبات البحث الأصلي دون دمج ملفات.",
    },
  },
  en: {
    heading: "Google search opportunities",
    intro: "Find search queries worth improving using your real store report.",
    privacy:
      "The file is analyzed on your device only; it is not uploaded or stored by Rooz SEO.",
    guide: "How to download the report",
    steps:
      "In Google Search Console, select your store property, open Performance → Search results → Export CSV. Extract the archive and select only Queries.csv.",
    console: "Open Google Search Console",
    instructions: "Official Google instructions",
    confirm:
      "I confirm this report belongs to the selected store. Rooz SEO cannot verify the file source.",
    choose: "Choose Queries CSV",
    bounds: "UTF-8, up to 1 MB and 1,000 rows. Arabic and English.",
    loading: "Reading report...",
    clear: "Remove report",
    ready: "Imported report analyzed",
    rows: "Search queries",
    clicks: "Clicks",
    impressions: "Impressions",
    ctr: "Click-through rate",
    position: "Average position",
    opportunity: "Opportunity",
    action: "What to do",
    query: "Search query",
    results: "Improvement priorities",
    all: "All opportunities",
    filter: "Opportunity type",
    noResults: "No queries in this sample match the current rules.",
    show: "Showing",
    from: "of",
    more: "Show more",
    download: "Download search opportunities",
    localNote:
      "Metrics cover imported rows only, not the store total. The date range and filters are those selected in Google; the app cannot verify them.",
    methodology: "How opportunities are selected",
    rules:
      "At least 20 impressions; position 1–10 with CTR below 2% for snippet review, position 4–20 for improving an existing page, and above 20 for content research. Opportunities are ordered by impressions. These are heuristics, not Google benchmarks or ranking guarantees.",
    kinds: {
      snippet: "Improve snippet",
      near_top: "Ranking opportunity",
      content: "Content opportunity",
    },
    actions: {
      snippet:
        "Check the page shown for this query in Search Console and improve its title and meta description for the search intent.",
      near_top:
        "Find the relevant page and improve its useful content and internal links.",
      content:
        "Check whether the query is relevant to your products; improve an existing page or create useful content if relevant.",
    },
    errors: {
      size: "The file is empty or exceeds the size limit.",
      format:
        "The report contains invalid or inconsistent values. Export it again as CSV.",
      headers:
        "Select the Queries file, not Pages, Chart data or a ZIP archive.",
      rows: "The report must contain 1–1,000 queries.",
      duplicate:
        "The report has duplicate queries. Export the original Queries table rather than combining files.",
    },
  },
} as const

type Filter = "all" | "snippet" | "near_top" | "content"

export function SearchOpportunityPanel({ store }: { store: StoreSummary }) {
  const { language } = useLanguage()
  const c = copy[language]
  const id = useId()
  const [confirmed, setConfirmed] = useState(false)
  const [queries, setQueries] = useState<SearchQuery[] | null>(null)
  const [error, setError] = useState<keyof typeof c.errors | null>(null)
  const [loading, setLoading] = useState(false)
  const [filter, setFilter] = useState<Filter>("all")
  const [limit, setLimit] = useState(10)
  const number = new Intl.NumberFormat(language)
  const percent = new Intl.NumberFormat(language, {
    style: "percent",
    maximumFractionDigits: 2,
  })
  const position = new Intl.NumberFormat(language, { maximumFractionDigits: 2 })
  const opportunities = queries ? findSearchOpportunities(queries) : []
  const filtered =
    filter === "all"
      ? opportunities
      : opportunities.filter((item) => item.kind === filter)
  const summary = queries ? summarizeQueries(queries) : null

  function clear() {
    setQueries(null)
    setError(null)
    setFilter("all")
    setLimit(10)
    setConfirmed(false)
  }

  async function readFile(file: File) {
    setQueries(null)
    setError(null)
    setFilter("all")
    setLimit(10)
    setLoading(true)
    try {
      if (file.size === 0 || file.size > MAX_QUERY_FILE_BYTES) {
        throw new QueryImportError("size")
      }
      if (!file.name.toLowerCase().endsWith(".csv")) {
        throw new QueryImportError("headers")
      }
      const text = new TextDecoder("utf-8", { fatal: true }).decode(
        await file.arrayBuffer(),
      )
      setQueries(parseSearchQueries(text))
    } catch (failure) {
      setError(failure instanceof QueryImportError ? failure.reason : "format")
    } finally {
      setLoading(false)
    }
  }

  function exportPlan() {
    downloadCsv("rooz-seo-search-opportunities.csv", [
      [
        c.query,
        c.clicks,
        c.impressions,
        c.ctr,
        c.position,
        c.opportunity,
        c.action,
      ],
      ...filtered.map((item) => [
        item.query,
        item.clicks,
        item.impressions,
        `${item.ctr.toFixed(2)}%`,
        item.position,
        c.kinds[item.kind],
        c.actions[item.kind],
      ]),
    ])
  }

  return (
    <section
      aria-label={c.heading}
      className="space-y-4 rounded-2xl border bg-card p-5 shadow-sm sm:p-6"
    >
      <div className="flex items-start gap-3">
        <div className="grid size-11 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
          <Search className="size-5" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <h2 className="text-lg font-semibold">{c.heading}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{c.intro}</p>
          <p className="mt-1 text-xs text-muted-foreground" dir="auto">
            {store.name} · {store.domain}
          </p>
        </div>
      </div>
      <details className="rounded-xl border bg-background/50">
        <summary className="cursor-pointer px-4 py-3 text-sm font-medium text-primary">
          {c.guide}
        </summary>
        <div className="space-y-2 border-t p-4 text-sm">
          <p>{c.steps}</p>
          <div className="flex flex-wrap gap-3">
            <a
              href="https://search.google.com/search-console"
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary underline underline-offset-4"
            >
              {c.console}
            </a>
            <a
              href="https://support.google.com/webmasters/answer/12919797"
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary underline underline-offset-4"
            >
              {c.instructions}
            </a>
          </div>
        </div>
      </details>
      <div className="space-y-3 rounded-xl border p-4">
        <p className="text-sm text-muted-foreground">{c.privacy}</p>
        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-1 size-4 shrink-0 accent-primary"
            disabled={loading}
            checked={confirmed}
            onChange={(event) => {
              if (event.target.checked) setConfirmed(true)
              else clear()
            }}
          />
          {c.confirm}
        </label>
        <label
          htmlFor={id}
          className="flex items-center gap-2 text-sm font-medium"
        >
          <Upload className="size-4 text-primary" aria-hidden="true" />
          {c.choose}
        </label>
        <input
          id={id}
          className="block w-full rounded-lg border bg-background text-sm file:me-3 file:border-0 file:bg-primary/10 file:px-3 file:py-2 file:text-primary disabled:opacity-50"
          type="file"
          accept=".csv,text/csv"
          disabled={!confirmed || loading}
          onChange={(event) => {
            const file = event.currentTarget.files?.[0]
            event.currentTarget.value = ""
            if (file && confirmed && !loading) void readFile(file)
          }}
        />
        <p className="text-xs text-muted-foreground">{c.bounds}</p>
        {loading && (
          <p role="status" className="text-sm">
            {c.loading}
          </p>
        )}
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {c.errors[error]}
          </p>
        )}
      </div>
      {summary && queries && (
        <div className="space-y-4 border-t pt-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p role="status" className="text-sm font-medium text-primary">
              {c.ready}
            </p>
            <button
              type="button"
              onClick={clear}
              className="text-sm text-muted-foreground underline"
            >
              {c.clear}
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[
              [c.rows, number.format(queries.length)],
              [c.clicks, number.format(summary.clicks)],
              [c.impressions, number.format(summary.impressions)],
              [c.ctr, percent.format(summary.ctr / 100)],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl bg-accent/50 p-3">
                <p className="text-xs text-muted-foreground">{label}</p>
                <p className="mt-1 break-all text-xl font-semibold tabular-nums">
                  {value}
                </p>
              </div>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">{c.localNote}</p>
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h3 className="font-semibold">{c.results}</h3>
              <label
                htmlFor={`${id}-filter`}
                className="mt-2 block text-xs text-muted-foreground"
              >
                {c.filter}
              </label>
              <select
                id={`${id}-filter`}
                className="mt-1 rounded-lg border bg-background px-3 py-2 text-sm"
                value={filter}
                onChange={(event) => {
                  setFilter(event.target.value as Filter)
                  setLimit(10)
                }}
              >
                <option value="all">{c.all}</option>
                <option value="snippet">{c.kinds.snippet}</option>
                <option value="near_top">{c.kinds.near_top}</option>
                <option value="content">{c.kinds.content}</option>
              </select>
            </div>
            {filtered.length > 0 && (
              <button
                type="button"
                onClick={exportPlan}
                className="flex items-center gap-2 rounded-xl border bg-accent px-3 py-2 text-sm font-medium"
              >
                <ArrowDownToLine className="size-4" aria-hidden="true" />
                {c.download}
              </button>
            )}
          </div>
          <details className="rounded-xl border p-3 text-xs text-muted-foreground">
            <summary className="cursor-pointer font-medium text-primary">
              {c.methodology}
            </summary>
            <p className="mt-2">{c.rules}</p>
          </details>
          {filtered.length === 0 ? (
            <p className="rounded-xl bg-muted p-3 text-sm text-muted-foreground">
              {c.noResults}
            </p>
          ) : (
            <>
              <ul className="divide-y rounded-xl border">
                {filtered.slice(0, limit).map((item) => (
                  <li key={item.query} className="space-y-2 p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <p dir="auto" className="min-w-0 break-all font-semibold">
                        {item.query}
                      </p>
                      <span className="rounded-full bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
                        {c.kinds[item.kind]}
                      </span>
                    </div>
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      {[
                        [c.clicks, number.format(item.clicks)],
                        [c.impressions, number.format(item.impressions)],
                        [c.ctr, percent.format(item.ctr / 100)],
                        [c.position, position.format(item.position)],
                      ].map(([label, value]) => (
                        <div key={label}>
                          <p className="text-xs text-muted-foreground">
                            {label}
                          </p>
                          <p className="text-sm font-medium tabular-nums">
                            {value}
                          </p>
                        </div>
                      ))}
                    </div>
                    <p className="rounded-lg bg-muted/60 p-3 text-sm">
                      {c.actions[item.kind]}
                    </p>
                  </li>
                ))}
              </ul>
              <div className="flex flex-wrap items-center justify-between gap-2 text-sm text-muted-foreground">
                <span>
                  {c.show} {number.format(Math.min(limit, filtered.length))}{" "}
                  {c.from} {number.format(filtered.length)}
                </span>
                {limit < filtered.length && (
                  <button
                    type="button"
                    className="rounded-lg border px-3 py-2 text-primary"
                    onClick={() => setLimit((value) => value + 10)}
                  >
                    {c.more}
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      )}
    </section>
  )
}
