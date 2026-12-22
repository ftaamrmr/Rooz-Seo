import { ChartNoAxesCombined, Download } from "lucide-react"
import { useId, useState } from "react"
import { useLanguage } from "@/components/LanguageProvider"
import type { StoreSummary } from "@/lib/api"
import {
  BenchmarkImportError,
  type BenchmarkReport,
  benchmarkComparison,
  MAX_LIGHTHOUSE_FILE_BYTES,
  type MetricKey,
  parseBenchmarkReport,
} from "@/lib/competitor-benchmark"
import { downloadCsv } from "@/lib/csv-export"

const copy = {
  ar: {
    heading: "مقارنة المتجر مع منافس",
    intro:
      "قارن سرعة وصفحات متجرك مع صفحة منافسة من تقارير Lighthouse الحقيقية.",
    guide: "كيف أحصل على التقريرين؟",
    instructions:
      "على Chrome للكمبيوتر: افتح صفحة عامة من متجرك، ثم DevTools ← Lighthouse ← Navigation. اختر الجوال وفعّل Performance وSEO، وأنشئ التقرير ثم اختر Save as JSON من القائمة. كرر لنفس نوع الصفحة لدى المنافس وبنفس الإعدادات.",
    guideLink: "دليل Chrome الرسمي",
    privacy:
      "تُحلّل الملفات على جهازك فقط، ولا تُرفع إلى الخادم. استخدم صفحات عامة متشابهة وتجنب التقارير من صفحات خاصة.",
    confirm:
      "أؤكد أن الملفين يخصان صفحتين عامتين متشابهتين. مصدر التقارير غير متحقق منه آليًا.",
    store: "تقرير متجرك",
    competitor: "تقرير المنافس",
    choose: "JSON (حتى 5 ميجابايت)",
    reading: "جارٍ قراءة التقرير...",
    ready: "تمت قراءة التقرير",
    clear: "إزالة التقريرين",
    mobile: "الجوال",
    desktop: "الكمبيوتر",
    version: "إصدار Lighthouse",
    warnings: "تحذيرات في التقرير",
    compare: "نتائج المقارنة",
    compatible:
      "إعدادات الاختبار المسجلة متوافقة. الأرقام تخص تشغيلًا معمليًا واحدًا لكل صفحة وقد تتغير.",
    incompatible:
      "ظروف القياس غير متوافقة أو غير مكتملة أو متباعدة زمنيًا. تُعرض القيم منفصلة دون حساب فرق الأداء.",
    scope:
      "هذه مقارنة لصفحتين فقط؛ لا تقيس ترتيب المنافس أو زياراته أو مبيعاته أو تجربة كل المستخدمين.",
    metric: "المؤشر",
    gap: "الفرق (متجرك − المنافس)",
    higher: "الأعلى أفضل",
    lower: "الأقل أفضل",
    notMeasured: "غير متاح",
    noMetrics: "لا توجد مقاييس رقمية مدعومة في الملفين.",
    opportunities: "فرص تحسين متجرك",
    competitorPass: "نجح هذا الفحص لدى المنافس في التقرير المقارن",
    review: "يحتاج مراجعة في تقرير متجرك",
    noOpportunities:
      "لا توجد ملاحظات من الفحوص المدعومة المسجلة. لا يعني ذلك أن كل الفحوص ناجحة.",
    download: "تنزيل خطة المقارنة",
    source: "المصدر المستورد",
    metrics: {
      performance: "أداء الصفحة / 100",
      seo: "فحص SEO / 100",
      "largest-contentful-paint": "ظهور المحتوى الرئيسي (LCP)",
      "first-contentful-paint": "أول ظهور للمحتوى (FCP)",
      "total-blocking-time": "زمن حجب التفاعل (TBT)",
      "cumulative-layout-shift": "ثبات التخطيط (CLS)",
    },
    reviews: {
      "document-title": "أضف عنوانًا واضحًا وفريدًا للصفحة.",
      "meta-description": "راجع الوصف التعريفي للصفحة.",
      "http-status-code": "تحقق من استجابة الصفحة الصحيحة مع الدعم الفني.",
      "is-crawlable": "راجع قيود الفهرسة وتأكد من أنها مقصودة.",
      "robots-txt": "راجع ملف robots.txt مع دعم المنصة.",
      canonical: "تحقق من الرابط الأساسي للصفحة.",
      "image-alt": "أضف وصفًا بديلًا دقيقًا للصور اللازمة.",
      "link-text": "استخدم نصوص روابط تصف وجهتها.",
      "crawlable-anchors": "تحقق من أن الروابط يمكن اكتشافها.",
      viewport: "راجع ملاءمة عرض الصفحة للجوال.",
    },
    errors: {
      size: "الملف فارغ أو أكبر من الحد المسموح.",
      format:
        "الملف ليس تقرير Lighthouse Navigation مدعومًا أو لا يحتوي على مؤشرات قابلة للقراءة.",
      domain:
        "عنوان الصفحة لا يطابق المتجر المحدد، أو حدث انتقال إلى نطاق مختلف، أو يوجد رابط غير مدعوم. استخدم صفحة عامة دون استعلامات.",
      same: "تقرير المنافس يخص نطاق متجرك نفسه. اختر منافسًا مختلفًا.",
      runtime: "يحتوي التقرير على خطأ تشغيل. أعد الفحص.",
    },
  },
  en: {
    heading: "Competitor page benchmark",
    intro:
      "Compare your page's speed and technical SEO with a competitor using measured Lighthouse reports.",
    guide: "How do I get both reports?",
    instructions:
      "In desktop Chrome, open a public store page, then DevTools → Lighthouse → Navigation. Choose mobile and enable Performance and SEO, generate a report, then use Save as JSON. Repeat with a comparable competitor page and the same settings.",
    guideLink: "Official Chrome guide",
    privacy:
      "Files are analyzed on your device only, not uploaded. Use comparable public pages and avoid reports from private pages.",
    confirm:
      "I confirm these are comparable public pages. Report provenance is not independently verified.",
    store: "Your store report",
    competitor: "Competitor report",
    choose: "JSON (up to 5 MB)",
    reading: "Reading report...",
    ready: "Report read",
    clear: "Remove both reports",
    mobile: "Mobile",
    desktop: "Desktop",
    version: "Lighthouse version",
    warnings: "Report warnings",
    compare: "Comparison results",
    compatible:
      "Recorded test settings match. These numbers come from one lab run per page and may vary.",
    incompatible:
      "Test conditions differ, are incomplete, or are too far apart in time. Values are shown separately without a performance delta.",
    scope:
      "This compares two pages only, not competitor search positions, traffic, sales or all users' experience.",
    metric: "Metric",
    gap: "Delta (your page − competitor)",
    higher: "Higher is better",
    lower: "Lower is better",
    notMeasured: "Not available",
    noMetrics:
      "No supported numeric measurements were present in either report.",
    opportunities: "Your improvement opportunities",
    competitorPass: "Competitor passed this check in its imported report",
    review: "Needs review in your report",
    noOpportunities:
      "No supported review findings were recorded. This does not establish that every audit passed.",
    download: "Download benchmark plan",
    source: "Imported source",
    metrics: {
      performance: "Performance / 100",
      seo: "SEO audit / 100",
      "largest-contentful-paint": "Largest Contentful Paint (LCP)",
      "first-contentful-paint": "First Contentful Paint (FCP)",
      "total-blocking-time": "Total Blocking Time (TBT)",
      "cumulative-layout-shift": "Cumulative Layout Shift (CLS)",
    },
    reviews: {
      "document-title": "Add a clear and unique page title.",
      "meta-description": "Review the page's meta description.",
      "http-status-code":
        "Verify a successful page response with technical support.",
      "is-crawlable":
        "Review indexing restrictions and confirm they are intended.",
      "robots-txt": "Review robots.txt with platform support.",
      canonical: "Verify the page's canonical URL.",
      "image-alt": "Add accurate alternative text to relevant images.",
      "link-text": "Use link text that describes its destination.",
      "crawlable-anchors": "Check that links are discoverable.",
      viewport: "Review mobile viewport suitability.",
    },
    errors: {
      size: "The file is empty or exceeds the size limit.",
      format:
        "This is not a supported Lighthouse navigation report or has no readable metrics.",
      domain:
        "The URL does not match the chosen store, crossed domains, or is unsupported. Use a public page without query parameters.",
      same: "The competitor report is from your store's domain. Choose a different competitor.",
      runtime: "The report contains a runtime error. Run the test again.",
    },
  },
} as const

type Slot = "store" | "competitor"
type ErrorKey = keyof typeof copy.en.errors

export function CompetitorBenchmarkPanel({ store }: { store: StoreSummary }) {
  const { language } = useLanguage()
  const c = copy[language]
  const id = useId()
  const [confirmed, setConfirmed] = useState(false)
  const [reports, setReports] = useState<
    Partial<Record<Slot, BenchmarkReport>>
  >({})
  const [errors, setErrors] = useState<Partial<Record<Slot, ErrorKey>>>({})
  const [loading, setLoading] = useState<Slot | null>(null)
  const own = reports.store
  const competitor = reports.competitor
  const result = own && competitor ? benchmarkComparison(own, competitor) : null
  const date = new Intl.DateTimeFormat(language, {
    dateStyle: "medium",
    timeStyle: "short",
  })
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: 3 })

  function clear() {
    setReports({})
    setErrors({})
    setConfirmed(false)
  }

  async function readFile(slot: Slot, file: File) {
    setLoading(slot)
    setReports((current) => ({ ...current, [slot]: undefined }))
    setErrors((current) => ({ ...current, [slot]: undefined }))
    try {
      if (!file.size || file.size > MAX_LIGHTHOUSE_FILE_BYTES) {
        throw new BenchmarkImportError("size")
      }
      if (!file.name.toLowerCase().endsWith(".json")) {
        throw new BenchmarkImportError("format")
      }
      const raw = new TextDecoder("utf-8", { fatal: true }).decode(
        await file.arrayBuffer(),
      )
      const report = parseBenchmarkReport(raw, store.domain, slot)
      setReports((current) => ({ ...current, [slot]: report }))
    } catch (error) {
      setErrors((current) => ({
        ...current,
        [slot]: error instanceof BenchmarkImportError ? error.reason : "format",
      }))
    } finally {
      setLoading(null)
    }
  }

  function metricValue(key: MetricKey, value: number | undefined) {
    if (value === undefined) return c.notMeasured
    if (
      key === "performance" ||
      key === "seo" ||
      key === "cumulative-layout-shift"
    ) {
      return number.format(value)
    }
    return `${number.format(value / 1000)} s`
  }

  function deltaValue(
    key: MetricKey,
    a: number | undefined,
    b: number | undefined,
  ) {
    if (!result?.comparable || a === undefined || b === undefined)
      return c.notMeasured
    const difference = a - b
    return metricValue(key, difference)
  }

  function exportPlan() {
    if (!own || !competitor || !result) return
    downloadCsv("rooz-seo-competitor-benchmark.csv", [
      [c.scope, result.comparable ? c.compatible : c.incompatible],
      [c.source, own.source, competitor.source],
      [
        c.metric,
        `${own.host}${own.path}`,
        `${competitor.host}${competitor.path}`,
        c.gap,
      ],
      ["Lighthouse", own.version, competitor.version],
      ["Date", own.collectedAt, competitor.collectedAt],
      ["Device", own.device, competitor.device],
      ...result.metrics.map(({ key, own: a, other: b }) => [
        c.metrics[key],
        metricValue(key, a),
        metricValue(key, b),
        deltaValue(key, a, b),
      ]),
      [c.opportunities, c.review],
      ...result.opportunities.map(({ key, observedGap }) => [
        c.reviews[key],
        observedGap ? c.competitorPass : c.review,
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
          <ChartNoAxesCombined className="size-5" aria-hidden="true" />
        </div>
        <div>
          <h2 className="text-lg font-semibold">{c.heading}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{c.intro}</p>
        </div>
      </div>
      <details className="rounded-xl border bg-background/50 text-sm">
        <summary className="cursor-pointer px-4 py-3 font-medium text-primary">
          {c.guide}
        </summary>
        <div className="space-y-2 border-t p-4">
          <p>{c.instructions}</p>
          <a
            href="https://developer.chrome.com/docs/lighthouse/overview"
            target="_blank"
            rel="noopener noreferrer"
            className="font-medium text-primary underline"
          >
            {c.guideLink}
          </a>
        </div>
      </details>
      <p className="text-xs text-muted-foreground">{c.privacy}</p>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={confirmed}
          disabled={loading !== null}
          className="mt-1 size-4 shrink-0 accent-primary"
          onChange={(event) => {
            if (event.target.checked) setConfirmed(true)
            else clear()
          }}
        />
        {c.confirm}
      </label>
      <div className="grid gap-3 md:grid-cols-2">
        {(["store", "competitor"] as const).map((slot) => {
          const report = reports[slot]
          const error = errors[slot]
          return (
            <div key={slot} className="space-y-2 rounded-xl border p-3">
              <label
                htmlFor={`${id}-${slot}`}
                className="block text-sm font-medium"
              >
                {c[slot]}
              </label>
              <input
                id={`${id}-${slot}`}
                type="file"
                accept=".json,application/json"
                disabled={!confirmed || loading !== null}
                className="block w-full rounded-lg border bg-background text-sm file:me-3 file:border-0 file:bg-primary/10 file:px-3 file:py-2 file:text-primary disabled:opacity-50"
                onChange={(event) => {
                  const file = event.currentTarget.files?.[0]
                  event.currentTarget.value = ""
                  if (file && confirmed && !loading) void readFile(slot, file)
                }}
              />
              <p className="text-xs text-muted-foreground">{c.choose}</p>
              {loading === slot && (
                <p role="status" className="text-sm">
                  {c.reading}
                </p>
              )}
              {error && (
                <p role="alert" className="text-sm text-destructive">
                  {c.errors[error]}
                </p>
              )}
              {report && (
                <div className="rounded-lg bg-muted/50 p-3 text-xs">
                  <p className="font-medium text-primary">{c.ready}</p>
                  <p dir="ltr" className="mt-1 break-all">
                    {report.host}
                    {report.path}
                  </p>
                  <p className="mt-1 text-muted-foreground">
                    {c[report.device]} ·{" "}
                    {date.format(new Date(report.collectedAt))}
                  </p>
                  <p className="mt-1 text-muted-foreground">
                    {c.version}: {report.version}
                  </p>
                  {report.warningCount !== null && report.warningCount > 0 && (
                    <p className="mt-1 text-muted-foreground">
                      {c.warnings}: {number.format(report.warningCount)}
                    </p>
                  )}
                </div>
              )}
            </div>
          )
        })}
      </div>
      {(own || competitor) && (
        <button
          type="button"
          onClick={clear}
          disabled={loading !== null}
          className="text-sm text-muted-foreground underline disabled:opacity-50"
        >
          {c.clear}
        </button>
      )}
      {result && (
        <div className="space-y-4 border-t pt-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="font-semibold">{c.compare}</h3>
            <button
              type="button"
              onClick={exportPlan}
              className="inline-flex min-h-10 items-center gap-2 rounded-xl border bg-accent px-3 text-sm font-medium text-accent-foreground"
            >
              <Download className="size-4" aria-hidden="true" />
              {c.download}
            </button>
          </div>
          <p role="status" className="rounded-xl bg-muted/60 p-3 text-sm">
            {result.comparable ? c.compatible : c.incompatible}
          </p>
          {result.metrics.length > 0 ? (
            <div className="overflow-x-auto rounded-xl border">
              <table className="w-full min-w-[420px] text-start text-sm">
                <thead className="bg-muted/40 text-xs text-muted-foreground">
                  <tr>
                    <th scope="col" className="p-3 text-start">
                      {c.metric}
                    </th>
                    <th scope="col" className="p-3 text-start">
                      {c.store}
                    </th>
                    <th scope="col" className="p-3 text-start">
                      {c.competitor}
                    </th>
                    <th scope="col" className="p-3 text-start">
                      {c.gap}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {result.metrics.map(({ key, own: a, other: b }) => (
                    <tr key={key}>
                      <th scope="row" className="p-3 text-start font-medium">
                        {c.metrics[key]}
                        <span className="mt-1 block text-xs font-normal text-muted-foreground">
                          {key === "performance" || key === "seo"
                            ? c.higher
                            : c.lower}
                        </span>
                      </th>
                      <td className="p-3 tabular-nums">
                        {metricValue(key, a)}
                      </td>
                      <td className="p-3 tabular-nums">
                        {metricValue(key, b)}
                      </td>
                      <td className="p-3 tabular-nums">
                        {deltaValue(key, a, b)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">{c.noMetrics}</p>
          )}
          <h3 className="font-semibold">{c.opportunities}</h3>
          {result.opportunities.length > 0 ? (
            <ul className="divide-y rounded-xl border">
              {result.opportunities.map(({ key, observedGap }) => (
                <li key={key} className="space-y-1 p-3">
                  <p className="text-sm font-medium">{c.reviews[key]}</p>
                  <p
                    className={`text-xs ${observedGap ? "text-primary" : "text-muted-foreground"}`}
                  >
                    {observedGap ? c.competitorPass : c.review}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">{c.noOpportunities}</p>
          )}
          <p className="text-xs text-muted-foreground">{c.scope}</p>
        </div>
      )}
    </section>
  )
}
