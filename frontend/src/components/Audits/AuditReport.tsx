import {
  AlertCircle,
  ClipboardCheck,
  FileSearch,
  ListChecks,
} from "lucide-react"
import type { AuditResultsPublic } from "@/client"
import { useLanguage } from "@/components/LanguageProvider"
import { auditCopy, findingAdvice, groupFindings } from "@/lib/audit-report"

export function AuditReport({ report }: { report: AuditResultsPublic }) {
  const { language } = useLanguage()
  const c = auditCopy[language]
  const groups = groupFindings(report.findings)
  const priorityCount = report.findings.filter(
    (finding) =>
      finding.severity === "critical" || finding.severity === "warning",
  ).length
  const severityLabel = (severity: string) =>
    severity === "critical"
      ? c.critical
      : severity === "warning"
        ? c.warning
        : c.info
  const number = new Intl.NumberFormat(language)
  const stats = [
    { label: c.pages, value: report.pages.length, icon: FileSearch },
    { label: c.findings, value: report.findings.length, icon: ListChecks },
    { label: c.priority, value: priorityCount, icon: AlertCircle },
  ]

  return (
    <section className="space-y-5" aria-label={c.review}>
      <div className="flex items-center gap-2">
        <ClipboardCheck className="size-5 text-primary" />
        <h2 className="text-xl font-semibold">{c.review}</h2>
      </div>
      {report.status !== "completed" && (
        <p className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-muted-foreground">
          {c.partial}
        </p>
      )}
      {report.pages.length === 0 && report.findings.length === 0 ? (
        <div className="rounded-2xl border bg-card p-8 text-center text-muted-foreground">
          <FileSearch className="mx-auto mb-3 size-9 text-primary/60" />
          <p>{c.noPages}</p>
        </div>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            {stats.map((stat) => (
              <article
                className="rounded-2xl border bg-card p-5"
                key={stat.label}
              >
                <stat.icon className="mb-3 size-5 text-primary" />
                <p className="text-sm text-muted-foreground">{stat.label}</p>
                <p className="mt-2 text-3xl font-semibold tabular-nums">
                  {number.format(stat.value)}
                </p>
              </article>
            ))}
          </div>
          <section className="rounded-2xl border bg-card">
            <div className="border-b p-5">
              <h3 className="text-lg font-semibold">{c.recommendations}</h3>
              <p className="mt-1 text-sm text-muted-foreground">
                {c.recommendationHint}
              </p>
            </div>
            {groups.length === 0 ? (
              <p className="p-5 text-sm text-muted-foreground">
                {c.noFindings}
              </p>
            ) : (
              <div className="divide-y">
                {groups.map((group, index) => {
                  const advice = findingAdvice(group.code, language)
                  return (
                    <article
                      key={`${group.severity}:${group.code}`}
                      className="space-y-3 p-5"
                    >
                      {index === 0 && (
                        <p className="text-xs font-semibold text-primary">
                          {c.firstFix}
                        </p>
                      )}
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="font-semibold">{advice.title}</h4>
                        <div className="flex items-center gap-2">
                          <span className="rounded-full bg-muted px-2.5 py-1 text-xs tabular-nums">
                            {number.format(group.findings.length)} ·{" "}
                            {c.affected}
                          </span>
                          <span
                            className={
                              group.severity === "critical"
                                ? "rounded-full bg-destructive/10 px-2.5 py-1 text-xs text-destructive"
                                : group.severity === "warning"
                                  ? "rounded-full bg-amber-500/10 px-2.5 py-1 text-xs text-amber-700 dark:text-amber-300"
                                  : "rounded-full bg-primary/10 px-2.5 py-1 text-xs text-primary"
                            }
                          >
                            {severityLabel(group.severity)}
                          </span>
                        </div>
                      </div>
                      <p className="text-sm leading-relaxed text-muted-foreground">
                        {advice.action}
                      </p>
                      <details className="rounded-lg border bg-background/40">
                        <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-primary">
                          {c.details}
                        </summary>
                        <ul className="max-h-72 divide-y overflow-auto border-t">
                          {group.findings.map((finding) => (
                            <li
                              className="space-y-1 p-3 text-sm"
                              key={finding.id}
                            >
                              <p
                                className="break-all text-muted-foreground"
                                dir="ltr"
                              >
                                {finding.url}
                              </p>
                              <p className="break-words">{finding.evidence}</p>
                            </li>
                          ))}
                        </ul>
                      </details>
                    </article>
                  )
                })}
              </div>
            )}
          </section>
          <section className="overflow-hidden rounded-2xl border bg-card">
            <h3 className="border-b p-5 text-lg font-semibold">{c.pageList}</h3>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[460px] text-sm">
                <thead className="bg-muted/40 text-muted-foreground">
                  <tr>
                    <th className="px-5 py-3 text-start font-medium">
                      {c.title}
                    </th>
                    <th className="px-5 py-3 text-start font-medium">
                      {c.status}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y">
                  {report.pages.map((page) => (
                    <tr key={page.id}>
                      <td className="max-w-sm px-5 py-3">
                        <p className="break-words font-medium">
                          {page.title || c.noTitle}
                        </p>
                        <p
                          className="mt-1 break-all text-xs text-muted-foreground"
                          dir="ltr"
                        >
                          {page.url}
                        </p>
                      </td>
                      <td className="px-5 py-3">
                        {page.error_type
                          ? c.pageError
                          : page.status_code || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </section>
  )
}
