import { Bot, SearchCheck } from "lucide-react"
import type { AuditResultsPublic } from "@/client"
import { useLanguage } from "@/components/LanguageProvider"
import { deriveGeoReadiness } from "@/lib/geo-readiness"

const copy = {
  ar: {
    heading: "جاهزية المحتوى لمحركات الإجابة (GEO)",
    intro:
      "راجع الأدلة الفنية التي قد تؤثر في اكتشاف المحتوى وفهمه وعرضه في البحث.",
    eligible: "صفحات HTML ناجحة في هذا الفحص",
    affected: "صفحات بها ملاحظات GEO مسجلة",
    review: "عرض الملاحظات وخطوات الإصلاح",
    noEvidence:
      "لا توجد ملاحظات GEO مسجلة في هذه العينة. لا يعني ذلك أن الجاهزية مؤكدة.",
    noPages: "لا توجد صفحات HTML ناجحة يمكن الاستناد إليها.",
    oldReport:
      "قد لا تتضمن التقارير القديمة الفحوص الجديدة. أعد الفحص للحصول على أحدث الأدلة.",
    limitation:
      "هذا فحص لإشارات HTML المتاحة فقط، وليس اختبارًا لظهور موقعك في ChatGPT أو Google AI، ولا يراجع robots.txt أو ترويسات HTTP أو المحتوى الناتج بعد JavaScript. لا توجد درجة GEO تقديرية.",
    guide: "إرشادات Google لتحسين الظهور في ميزات الذكاء الاصطناعي",
    notes: "ملاحظات",
    pages: "صفحات",
    categories: {
      discovery: {
        title: "الفهرسة وعرض المقتطفات",
        action:
          "تحقق من أن قيود الفهرسة والمقتطفات مقصودة؛ حافظ على خصوصية الصفحات الخاصة.",
      },
      clarity: {
        title: "وضوح محتوى الصفحة",
        action: "اكتب عناوين وأوصافًا واضحة ومتسقة مع المحتوى الفعلي.",
      },
      product: {
        title: "البيانات المنظمة",
        action:
          "راجع صياغة JSON-LD وحقول اسم ووصف المنتج المعلنة مع مطوّر القالب.",
      },
    },
  },
  en: {
    heading: "Answer engine readiness (GEO)",
    intro:
      "Review recorded technical evidence that may affect content discovery, understanding and search presentation.",
    eligible: "Successful HTML pages in this audit",
    affected: "Pages with recorded GEO notes",
    review: "View notes and repair steps",
    noEvidence:
      "No GEO notes were recorded in this sample. This does not establish readiness.",
    noPages: "No successfully fetched HTML pages are available as evidence.",
    oldReport:
      "Older reports may not include the new checks. Run another audit for current evidence.",
    limitation:
      "This checks available HTML signals only. It does not test visibility in ChatGPT or Google AI, robots.txt, HTTP headers or JavaScript-rendered content. There is no estimated GEO score.",
    guide: "Google guidance for generative AI search features",
    notes: "notes",
    pages: "pages",
    categories: {
      discovery: {
        title: "Indexing and snippet controls",
        action:
          "Confirm exclusions and snippet preferences are intentional; preserve private-page restrictions.",
      },
      clarity: {
        title: "Content clarity",
        action:
          "Write clear titles and descriptions that match the actual page.",
      },
      product: {
        title: "Structured data",
        action:
          "Review JSON-LD syntax and literal product name and description fields with your theme developer.",
      },
    },
  },
} as const

export function GeoReadinessPanel({
  report,
  onReview,
}: {
  report: AuditResultsPublic
  onReview: () => void
}) {
  const { language } = useLanguage()
  const c = copy[language]
  const analysis = deriveGeoReadiness(report)
  const number = new Intl.NumberFormat(language)
  return (
    <section
      className="space-y-4 rounded-2xl border bg-card p-5"
      aria-label={c.heading}
    >
      <div className="flex items-start gap-3">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-primary/10 text-primary">
          <Bot className="size-5" aria-hidden="true" />
        </span>
        <div>
          <h3 className="font-semibold">{c.heading}</h3>
          <p className="mt-1 text-sm text-muted-foreground">{c.intro}</p>
        </div>
      </div>
      <div className="grid grid-cols-2 gap-2">
        {(
          [
            [c.eligible, analysis.inspectedPages],
            [c.affected, analysis.affectedPages],
          ] as const
        ).map(([label, value]) => (
          <div key={label} className="rounded-xl bg-muted/50 p-3">
            <p className="text-xs text-muted-foreground">{label}</p>
            <p className="mt-1 text-2xl font-semibold tabular-nums">
              {number.format(value)}
            </p>
          </div>
        ))}
      </div>
      {analysis.findings.length > 0 ? (
        <>
          <ul className="divide-y rounded-xl border">
            {analysis.categories
              .filter((category) => category.count > 0)
              .map((category) => (
                <li key={category.key} className="space-y-2 p-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold">
                      {c.categories[category.key].title}
                    </p>
                    <span className="rounded-full bg-primary/10 px-2.5 py-1 text-xs text-primary">
                      {number.format(category.count)} {c.notes} ·{" "}
                      {number.format(category.pages)} {c.pages}
                    </span>
                  </div>
                  <p className="text-sm text-muted-foreground">
                    {c.categories[category.key].action}
                  </p>
                </li>
              ))}
          </ul>
          <button
            type="button"
            className="inline-flex min-h-10 items-center gap-2 rounded-xl bg-primary px-3 text-sm font-medium text-primary-foreground"
            onClick={onReview}
          >
            <SearchCheck className="size-4" aria-hidden="true" />
            {c.review}
          </button>
        </>
      ) : (
        <p className="rounded-xl bg-muted p-3 text-sm text-muted-foreground">
          {analysis.inspectedPages ? c.noEvidence : c.noPages}
        </p>
      )}
      <div className="space-y-2 text-xs text-muted-foreground">
        <p>{c.oldReport}</p>
        <p>{c.limitation}</p>
        <a
          href="https://developers.google.com/search/docs/fundamentals/ai-optimization-guide"
          target="_blank"
          rel="noopener noreferrer"
          className="font-medium text-primary underline underline-offset-4"
        >
          {c.guide}
        </a>
      </div>
    </section>
  )
}
