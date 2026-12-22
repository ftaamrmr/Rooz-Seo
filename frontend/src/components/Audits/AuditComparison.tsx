import { useQuery } from "@tanstack/react-query"
import { ArrowDownRight, ArrowUpRight, GitCompareArrows } from "lucide-react"
import type { AuditResultsPublic } from "@/client"
import { useLanguage } from "@/components/LanguageProvider"
import { apiRequest } from "@/lib/api"
import { type AuditReservation, findingAdvice } from "@/lib/audit-report"

const copy = {
  ar: {
    title: "ما الذي تغيّر منذ الفحص السابق؟",
    earlier: "مقارنة بالفحص المكتمل بتاريخ",
    scope:
      "تُقارن فقط صفحات HTML غير الفارغة التي أعادت HTTP 200 في الفحصين. غياب ملاحظة لا يثبت إصلاحها نهائيًا ولا تحسن ترتيب البحث.",
    shared: "صفحات مشتركة",
    disappeared: "ملاحظات لم تعد تظهر",
    added: "ملاحظات ظهرت حديثًا",
    unchanged: "ملاحظات مستمرة",
    noMatch: "لا توجد صفحات HTML غير فارغة أعادت HTTP 200 في الفحصين.",
    same: "لم تتغير الملاحظات المسجلة في الصفحات المشتركة.",
    details: "عرض الملاحظات المتغيرة",
    unavailable: "لا يمكن مقارنة هذه النتائج حاليًا.",
  },
  en: {
    title: "What changed since the previous audit?",
    earlier: "Compared with the completed audit on",
    scope:
      "Only nonempty HTML pages with HTTP 200 in both audits are compared. A missing finding does not prove a permanent fix or a ranking improvement.",
    shared: "Shared pages",
    disappeared: "Findings no longer observed",
    added: "Newly observed findings",
    unchanged: "Persistent findings",
    noMatch:
      "No nonempty HTML pages with HTTP 200 overlap between these audits.",
    same: "Recorded findings on shared pages have not changed.",
    details: "View changed findings",
    unavailable: "These results cannot be compared right now.",
  },
} as const

type Finding = AuditResultsPublic["findings"][number]

/** Only exact URL matches fetched as successful HTML in both reports are eligible. */
function successfulHtmlUrls(report: AuditResultsPublic) {
  return new Set(
    report.pages
      .filter(
        (page) =>
          !page.error_type &&
          page.status_code === 200 &&
          page.response_bytes > 0 &&
          /^text\/html(?:\s*;|\s*$)/i.test(page.content_type ?? ""),
      )
      .map((page) => page.url),
  )
}

function compareAudits(
  current: AuditResultsPublic,
  previous: AuditResultsPublic,
) {
  const oldUrls = successfulHtmlUrls(previous)
  const shared = new Set(
    [...successfulHtmlUrls(current)].filter((url) => oldUrls.has(url)),
  )
  // A finding is identified by its page URL and check, not its per-run database ID.
  const findingsByCheck = (report: AuditResultsPublic) =>
    new Map(
      report.findings
        .filter((finding) => shared.has(finding.url))
        .map((finding) => [
          JSON.stringify([finding.url, finding.code]),
          finding,
        ]),
    )
  const before = findingsByCheck(previous)
  const after = findingsByCheck(current)
  return {
    shared: shared.size,
    disappeared: [...before]
      .filter(([key]) => !after.has(key))
      .map(([, finding]) => finding),
    added: [...after]
      .filter(([key]) => !before.has(key))
      .map(([, finding]) => finding),
    persistent: [...after.keys()].filter((key) => before.has(key)).length,
  }
}

export function AuditComparison({
  current,
  previous,
  accountId,
}: {
  current: AuditResultsPublic
  previous: AuditReservation
  accountId: string
}) {
  const { language, t } = useLanguage()
  const c = copy[language]
  const baseline = useQuery({
    queryKey: ["audit-comparison", accountId, previous.id],
    queryFn: () =>
      apiRequest<AuditResultsPublic>(
        `/accounts/${accountId}/audit-reservations/${previous.id}/results`,
      ),
    retry: false,
    gcTime: 0,
    refetchOnMount: "always",
  })
  const comparison =
    baseline.isSuccess &&
    baseline.isFetchedAfterMount &&
    current.status === "completed" &&
    baseline.data.status === "completed" &&
    baseline.data.reservation_id === previous.id &&
    current.reservation_id !== previous.id
      ? compareAudits(current, baseline.data)
      : null
  const date = new Intl.DateTimeFormat(language, {
    dateStyle: "medium",
    timeStyle: "short",
  })
  const number = new Intl.NumberFormat(language)
  const deltaList = (title: string, findings: Finding[]) => (
    <div className="space-y-2 p-3">
      <h4 className="text-sm font-semibold">
        {title} ({number.format(findings.length)})
      </h4>
      {findings.map((finding) => (
        <div
          key={JSON.stringify([finding.url, finding.code])}
          className="rounded-lg bg-muted p-3 text-sm"
        >
          <p className="font-medium">
            {findingAdvice(finding.code, language).title}
          </p>
          <p className="mt-1 break-all text-xs text-muted-foreground" dir="ltr">
            {finding.url}
          </p>
        </div>
      ))}
    </div>
  )

  return (
    <section
      aria-label={c.title}
      className="min-w-0 rounded-2xl border bg-card p-5 shadow-sm"
    >
      <div className="flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-accent text-primary">
          <GitCompareArrows className="size-5" />
        </span>
        <div className="min-w-0">
          <h3 className="font-semibold">{c.title}</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {c.earlier} {date.format(new Date(previous.created_at))}
          </p>
        </div>
      </div>
      {baseline.isPending ||
      (!baseline.isFetchedAfterMount && baseline.isFetching) ? (
        <p role="status" className="mt-4 text-sm text-muted-foreground">
          {t("loading")}
        </p>
      ) : !comparison ? (
        <p role="alert" className="mt-4 text-sm text-muted-foreground">
          {c.unavailable}
        </p>
      ) : comparison.shared === 0 ? (
        <p className="mt-4 rounded-xl bg-muted p-3 text-sm text-muted-foreground">
          {c.noMatch}
        </p>
      ) : (
        <div className="mt-4 space-y-3">
          <p className="text-sm font-medium">
            {c.shared}: {number.format(comparison.shared)}
          </p>
          <div className="grid gap-2 sm:grid-cols-3">
            <div className="rounded-xl bg-accent p-3">
              <ArrowDownRight className="mb-2 size-4 text-primary" />
              <p className="text-xs text-accent-foreground">{c.disappeared}</p>
              <p className="mt-2 text-2xl font-semibold tabular-nums">
                {number.format(comparison.disappeared.length)}
              </p>
            </div>
            <div className="rounded-xl bg-muted p-3">
              <ArrowUpRight className="mb-2 size-4 text-amber-700 dark:text-amber-300" />
              <p className="text-xs text-muted-foreground">{c.added}</p>
              <p className="mt-2 text-2xl font-semibold tabular-nums">
                {number.format(comparison.added.length)}
              </p>
            </div>
            <div className="rounded-xl bg-muted p-3">
              <p className="mt-6 text-xs text-muted-foreground">
                {c.unchanged}
              </p>
              <p className="mt-2 text-2xl font-semibold tabular-nums">
                {number.format(comparison.persistent)}
              </p>
            </div>
          </div>
          {comparison.disappeared.length || comparison.added.length ? (
            <details className="rounded-xl border">
              <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-primary">
                {c.details}
              </summary>
              <div className="max-h-96 divide-y overflow-auto">
                {deltaList(c.disappeared, comparison.disappeared)}
                {deltaList(c.added, comparison.added)}
              </div>
            </details>
          ) : (
            <p className="text-sm text-muted-foreground">{c.same}</p>
          )}
        </div>
      )}
      <p className="mt-3 text-xs leading-relaxed text-muted-foreground">
        {c.scope}
      </p>
    </section>
  )
}
