import {
  AlertCircle,
  ClipboardCheck,
  Download,
  FileSearch,
  ListChecks,
} from "lucide-react"
import { useState } from "react"
import type { AuditResultsPublic } from "@/client"
import { ActionChecklist } from "@/components/Audits/ActionChecklist"
import { GeoReadinessPanel } from "@/components/Audits/GeoReadinessPanel"
import { useLanguage } from "@/components/LanguageProvider"
import { selectPlanTasks } from "@/lib/action-plan"
import {
  auditCopy,
  findingAdvice,
  findingDestination,
  groupFindings,
  sallaSeoGuide,
} from "@/lib/audit-report"

import { downloadCsv } from "@/lib/csv-export"
import { deriveGeoReadiness } from "@/lib/geo-readiness"

const repairCopy = {
  ar: {
    all: "جميع الملاحظات",
    priority: "ذات أولوية",
    other: "مراجعات أخرى",
    geo: "ملاحظات GEO",
    download: "تنزيل خطة الإصلاح CSV",
    noMatches: "لا توجد ملاحظات ضمن هذا التصنيف.",
    issue: "المشكلة",
    action: "الإجراء المقترح",
    where: "مكان التنفيذ",
    guide: "دليل إعدادات SEO في سلة",
    url: "رابط الصفحة",
    evidence: "الدليل",
    scope: "حالة الفحص",
    reportId: "معرّف التقرير",
    severity: "الأولوية",
    completed: "فحص مكتمل",
    partial: "فحص جزئي",
  },
  en: {
    all: "All findings",
    priority: "Priority only",
    other: "Other reviews",
    geo: "GEO notes",
    download: "Download repair plan CSV",
    noMatches: "No findings in this category.",
    issue: "Issue",
    action: "Suggested action",
    where: "Where to investigate",
    guide: "Salla SEO settings guide",
    url: "Page URL",
    evidence: "Evidence",
    scope: "Audit scope",
    reportId: "Report ID",
    severity: "Priority",
    completed: "Completed audit",
    partial: "Partial audit",
  },
} as const

type RepairFilter = "all" | "priority" | "other" | "geo"

export function AuditReport({ report }: { report: AuditResultsPublic }) {
  const { language } = useLanguage()
  const c = auditCopy[language]
  const plan = repairCopy[language]
  const [filter, setFilter] = useState<RepairFilter>("all")
  const groups = groupFindings(report.findings)
  const geo = deriveGeoReadiness(report)
  const tasks =
    report.status === "completed"
      ? selectPlanTasks(
          report.findings.map((finding) => ({
            target: finding.url,
            subject: finding.url,
            code: finding.code,
            priority:
              finding.severity === "critical"
                ? 0
                : finding.severity === "warning"
                  ? 1
                  : 2,
            ...findingAdvice(finding.code, language),
            destination: findingDestination(finding.code, language),
          })),
        )
      : []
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
  const visibleGroups =
    filter === "geo"
      ? groupFindings(geo.findings)
      : groups.filter(
          (group) =>
            filter === "all" ||
            (filter === "priority"
              ? group.severity === "critical" || group.severity === "warning"
              : group.severity !== "critical" && group.severity !== "warning"),
        )
  const number = new Intl.NumberFormat(language)
  const filters: { key: RepairFilter; label: string; count: number }[] = [
    { key: "all", label: plan.all, count: report.findings.length },
    { key: "priority", label: plan.priority, count: priorityCount },
    {
      key: "other",
      label: plan.other,
      count: report.findings.length - priorityCount,
    },
    { key: "geo", label: plan.geo, count: geo.findings.length },
  ]
  function exportPlan() {
    const rows: (string | number)[][] = [
      [
        plan.scope,
        plan.reportId,
        plan.severity,
        plan.issue,
        plan.action,
        plan.where,
        plan.url,
        plan.evidence,
      ],
    ]
    for (const group of groups) {
      const advice = findingAdvice(group.code, language)
      for (const finding of group.findings) {
        rows.push([
          report.status === "completed" ? plan.completed : plan.partial,
          report.reservation_id,
          severityLabel(group.severity),
          advice.title,
          advice.action,
          findingDestination(group.code, language),
          finding.url,
          finding.evidence,
        ])
      }
    }
    downloadCsv("rooz-seo-repair-plan.csv", rows)
  }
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
          <div className="grid gap-2 min-[390px]:grid-cols-3 sm:gap-3">
            {stats.map((stat) => (
              <article
                className="min-w-0 rounded-2xl border bg-card p-3 shadow-sm sm:p-5"
                key={stat.label}
              >
                <span className="mb-3 grid size-10 place-items-center rounded-xl bg-accent text-primary">
                  <stat.icon className="size-5" />
                </span>
                <p className="text-xs text-muted-foreground sm:text-sm">
                  {stat.label}
                </p>
                <p className="mt-2 text-3xl font-semibold tabular-nums">
                  {number.format(stat.value)}
                </p>
              </article>
            ))}
          </div>
          <ActionChecklist
            tasks={tasks}
            scope="technical"
            key={report.reservation_id}
          />
          <GeoReadinessPanel
            report={report}
            onReview={() => setFilter("geo")}
          />
          <section className="rounded-2xl border bg-card">
            <div className="border-b p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h3 className="text-lg font-semibold">{c.recommendations}</h3>
                  <p className="mt-1 text-sm leading-relaxed text-muted-foreground">
                    {c.recommendationHint}
                  </p>
                </div>
                {groups.length > 0 && (
                  <button
                    type="button"
                    onClick={exportPlan}
                    className="inline-flex min-h-10 items-center gap-2 rounded-xl border bg-accent px-3 text-sm font-medium text-accent-foreground"
                  >
                    <Download className="size-4 shrink-0" />
                    {plan.download}
                  </button>
                )}
              </div>
              {groups.length > 0 && (
                <a
                  className="mt-3 inline-block text-xs font-medium text-primary underline underline-offset-4"
                  href={sallaSeoGuide}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {plan.guide}
                </a>
              )}
              {groups.length > 0 && (
                <div className="mt-4 flex flex-wrap gap-2">
                  {filters.map(({ key, label, count }) => (
                    <button
                      key={key}
                      type="button"
                      aria-pressed={filter === key}
                      onClick={() => setFilter(key)}
                      className={`inline-flex min-h-10 items-center gap-2 rounded-xl border px-3 text-sm font-medium ${filter === key ? "bg-primary text-primary-foreground border-primary" : "bg-card text-muted-foreground hover:bg-muted"}`}
                    >
                      {label}{" "}
                      <span className="tabular-nums">
                        {number.format(count)}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>
            {groups.length === 0 ? (
              <p className="p-5 text-sm text-muted-foreground">
                {c.noFindings}
              </p>
            ) : visibleGroups.length === 0 ? (
              <p className="p-5 text-sm text-muted-foreground">
                {plan.noMatches}
              </p>
            ) : (
              <div className="divide-y">
                {visibleGroups.map((group) => {
                  const advice = findingAdvice(group.code, language)
                  return (
                    <article
                      key={`${group.severity}:${group.code}`}
                      className={`space-y-3 p-5 ${group === groups[0] ? "bg-primary/5" : ""}`}
                    >
                      {group === groups[0] && (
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
                      <div className="rounded-lg bg-muted/60 p-3 text-sm">
                        <p className="font-medium">{plan.where}</p>
                        <p className="mt-1 leading-relaxed text-muted-foreground">
                          {findingDestination(group.code, language)}
                        </p>
                      </div>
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
