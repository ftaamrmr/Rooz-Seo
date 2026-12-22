import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowUpLeft,
  ArrowUpRight,
  CheckCircle2,
  Clock3,
  FileSearch,
  Plus,
  Store as StoreIcon,
} from "lucide-react"
import type { AuditResultsPublic } from "@/client"
import { useLanguage } from "@/components/LanguageProvider"
import useAuth from "@/hooks/useAuth"
import {
  type AccountSummary,
  apiRequest,
  type Collection,
  type StoreSummary,
} from "@/lib/api"
import {
  type AuditReservation,
  auditCopy,
  auditStatus,
  isActiveAudit,
} from "@/lib/audit-report"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({ meta: [{ title: "Dashboard - Rooz SEO" }] }),
})

const dashboardCopy = {
  ar: {
    approved: "نطاقات معتمدة",
    pending: "تنتظر الاعتماد",
    latestAudit: "آخر فحص",
    auditFor: "تقرير المتجر",
    viewReport: "عرض تقرير الفحص",
    viewStores: "إدارة المتاجر",
    noReport: "لم يُسجل فحص لهذا المتجر بعد.",
    approveHint: "انتظر اعتماد نطاق متجرك قبل طلب الفحص.",
    startHint: "انتقل إلى تدقيق SEO للاطلاع على خيارات الفحص.",
  },
  en: {
    approved: "Approved domains",
    pending: "Awaiting approval",
    latestAudit: "Latest audit",
    auditFor: "Store report",
    viewReport: "View audit report",
    viewStores: "Manage stores",
    noReport: "No audit has been recorded for this store yet.",
    approveHint: "Your store domain needs approval before requesting an audit.",
    startHint: "Open SEO Audits to see available inspection options.",
  },
} as const

function Dashboard() {
  const { user: currentUser } = useAuth()
  const { t, language } = useLanguage()
  const c = dashboardCopy[language]
  const accountsQuery = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Collection<AccountSummary>>("/accounts"),
  })
  const storesQuery = useQuery({
    queryKey: ["stores"],
    queryFn: () => apiRequest<Collection<StoreSummary>>("/stores"),
    enabled: Boolean(accountsQuery.data?.count),
  })
  const number = new Intl.NumberFormat(language)
  const stores = storesQuery.isSuccess ? storesQuery.data.data : []
  const approved = stores.filter((store) => store.crawl_approved_at).length
  const metrics = [
    { label: t("totalStores"), value: stores.length, icon: StoreIcon },
    { label: c.approved, value: approved, icon: CheckCircle2 },
    { label: c.pending, value: stores.length - approved, icon: Clock3 },
  ]

  return (
    <div className="space-y-6">
      <header className="rooz-brand-gradient rounded-3xl p-6 shadow-sm sm:p-8">
        <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-center">
          <div className="min-w-0">
            <h1 className="break-words text-2xl font-semibold tracking-tight sm:text-3xl">
              {t("welcome")}, {currentUser?.full_name || currentUser?.email}
            </h1>
            <p className="mt-2 text-sm leading-6 text-white/85">
              {t("dashboardDescription")}
            </p>
          </div>
          <Link
            to="/onboarding"
            className="inline-flex min-h-11 shrink-0 items-center justify-center gap-2 rounded-xl bg-white px-4 text-sm font-semibold text-[#145337] shadow-sm transition hover:bg-green-50"
          >
            <Plus className="size-4" />
            {t("addStore")}
          </Link>
        </div>
      </header>

      {accountsQuery.isPending ||
      (accountsQuery.isSuccess &&
        accountsQuery.data.count > 0 &&
        storesQuery.isPending) ? (
        <div
          role="status"
          className="rounded-2xl border bg-card p-6 text-muted-foreground"
        >
          {t("loading")}
        </div>
      ) : accountsQuery.isError ||
        (accountsQuery.data?.count && storesQuery.isError) ? (
        <section
          role="alert"
          className="rounded-2xl border border-destructive/30 bg-card p-6"
        >
          <h2 className="font-semibold">{t("errorTitle")}</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {t("networkError")}
          </p>
          <button
            type="button"
            className="mt-4 text-sm font-medium text-primary"
            onClick={() => {
              if (accountsQuery.isError) void accountsQuery.refetch()
              else void storesQuery.refetch()
            }}
          >
            {t("retry")}
          </button>
        </section>
      ) : accountsQuery.data?.count === 0 || stores.length === 0 ? (
        <section className="flex flex-col items-start gap-4 rounded-2xl border bg-card p-6 shadow-sm sm:p-8">
          <span className="grid size-12 place-items-center rounded-2xl bg-primary/10 text-primary">
            <StoreIcon className="size-6" />
          </span>
          <h2 className="text-xl font-semibold">{t("noStoresTitle")}</h2>
          <p className="max-w-lg text-sm leading-6 text-muted-foreground">
            {t("noStoresDescription")}
          </p>
          <Link
            to="/onboarding"
            className="inline-flex min-h-11 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground"
          >
            {t("setupStore")}
          </Link>
        </section>
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-3">
            {metrics.map(({ label, value, icon: Icon }) => (
              <article
                key={label}
                className="flex items-center gap-4 rounded-2xl border bg-card p-5 shadow-sm"
              >
                <span className="grid size-12 shrink-0 place-items-center rounded-xl bg-accent text-primary">
                  <Icon className="size-5" />
                </span>
                <div className="min-w-0">
                  <p className="text-sm text-muted-foreground">{label}</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums">
                    {number.format(value)}
                  </p>
                </div>
              </article>
            ))}
          </div>
          <div className="grid items-start gap-5 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
            <section className="min-w-0 overflow-hidden rounded-2xl border bg-card shadow-sm">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b px-5 py-4">
                <h2 className="font-semibold">{t("latestActivity")}</h2>
                <Link
                  to="/stores"
                  className="text-sm font-medium text-primary hover:underline"
                >
                  {c.viewStores}
                </Link>
              </div>
              <div className="divide-y">
                {stores.map((store) => {
                  const Arrow = language === "ar" ? ArrowUpLeft : ArrowUpRight
                  return (
                    <article
                      className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between"
                      key={store.id}
                    >
                      <div className="flex min-w-0 items-start gap-3">
                        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-accent text-primary">
                          <StoreIcon className="size-5" />
                        </span>
                        <div className="min-w-0">
                          <p className="break-words font-semibold">
                            {store.name}
                          </p>
                          <p
                            className="mt-1 break-all text-sm text-muted-foreground"
                            dir="ltr"
                          >
                            {store.domain}
                          </p>
                          <p className="mt-2 inline-flex items-center gap-1.5 text-xs text-muted-foreground">
                            {store.crawl_approved_at ? (
                              <CheckCircle2 className="size-4 shrink-0 text-primary" />
                            ) : (
                              <Clock3 className="size-4 shrink-0" />
                            )}
                            {t(
                              store.crawl_approved_at
                                ? "approvalGranted"
                                : "approvalPending",
                            )}
                          </p>
                        </div>
                      </div>
                      <Link
                        to="/audits"
                        search={{ store: store.id }}
                        className="inline-flex min-h-10 shrink-0 items-center justify-center gap-2 rounded-xl bg-accent px-3 text-sm font-semibold text-primary hover:underline"
                      >
                        {t("openAudit")}
                        <Arrow className="size-4" />
                      </Link>
                    </article>
                  )
                })}
              </div>
            </section>
            <LatestAudit key={stores[0].id} store={stores[0]} />
          </div>
        </>
      )}
    </div>
  )
}

// The recap is scoped to the displayed store and shows only server-returned data.
function LatestAudit({ store }: { store: StoreSummary }) {
  const { t, language } = useLanguage()
  const c = dashboardCopy[language]
  const reportCopy = auditCopy[language]
  const base = `/accounts/${store.account_id}/audit-reservations`
  const latest = useQuery({
    queryKey: ["dashboard-latest-audit", store.account_id, store.id],
    queryFn: () =>
      apiRequest<AuditReservation[]>(
        `${base}?store_id=${encodeURIComponent(store.id)}&limit=1`,
      ),
    retry: false,
    gcTime: 0,
    refetchOnMount: "always",
    refetchInterval: (query) =>
      query.state.data?.some(isActiveAudit) ? 5000 : false,
  })
  const audit =
    latest.isSuccess && latest.isFetchedAfterMount ? latest.data[0] : undefined
  const report = useQuery({
    queryKey: ["dashboard-audit-results", store.account_id, audit?.id],
    queryFn: () =>
      apiRequest<AuditResultsPublic>(`${base}/${audit?.id}/results`),
    enabled: audit?.status === "completed",
    retry: false,
    gcTime: 0,
    refetchOnMount: "always",
  })
  const number = new Intl.NumberFormat(language)
  const date = new Intl.DateTimeFormat(language, {
    dateStyle: "medium",
    timeStyle: "short",
  })
  const summary =
    report.isSuccess &&
    report.isFetchedAfterMount &&
    report.data.status === "completed" &&
    audit?.status === "completed"
      ? report.data
      : undefined

  return (
    <section
      className="min-w-0 rounded-2xl border bg-card p-5 shadow-sm"
      aria-label={c.latestAudit}
    >
      <div className="flex items-start gap-3">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-accent text-primary">
          <FileSearch className="size-5" />
        </span>
        <div className="min-w-0">
          <h2 className="font-semibold">{c.latestAudit}</h2>
          <p className="mt-1 break-words text-sm text-muted-foreground">
            {c.auditFor}: {store.name}
          </p>
        </div>
      </div>
      {latest.isPending ||
      (!latest.isFetchedAfterMount && latest.isFetching) ? (
        <p role="status" className="mt-4 text-sm text-muted-foreground">
          {t("loading")}
        </p>
      ) : latest.isError ? (
        <div role="alert" className="mt-4 text-sm">
          <p className="text-muted-foreground">{t("networkError")}</p>
          <button
            type="button"
            className="mt-2 font-medium text-primary"
            onClick={() => latest.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      ) : !audit ? (
        <div className="mt-5 rounded-xl bg-muted p-4">
          <p className="text-sm font-medium">{c.noReport}</p>
          <p className="mt-2 text-sm leading-6 text-muted-foreground">
            {store.crawl_approved_at ? c.startHint : c.approveHint}
          </p>
        </div>
      ) : (
        <div className="mt-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="rounded-full bg-accent px-3 py-1.5 text-xs font-medium text-accent-foreground">
              {auditStatus(audit, language)}
            </span>
            <p className="text-xs text-muted-foreground">
              {date.format(new Date(audit.created_at))}
            </p>
          </div>
          {audit.status === "completed" &&
            (report.isPending ||
            (!report.isFetchedAfterMount && report.isFetching) ? (
              <p role="status" className="text-sm text-muted-foreground">
                {t("loading")}
              </p>
            ) : report.isError ? (
              <p role="alert" className="text-sm text-muted-foreground">
                {t("networkError")}
              </p>
            ) : summary ? (
              <div className="grid grid-cols-2 gap-2">
                <div className="rounded-xl bg-muted p-3">
                  <p className="text-xs text-muted-foreground">
                    {reportCopy.pages}
                  </p>
                  <p className="mt-1 text-xl font-semibold tabular-nums">
                    {number.format(summary.pages.length)}
                  </p>
                </div>
                <div className="rounded-xl bg-muted p-3">
                  <p className="text-xs text-muted-foreground">
                    {reportCopy.priority}
                  </p>
                  <p className="mt-1 text-xl font-semibold tabular-nums">
                    {number.format(
                      summary.findings.filter(
                        (finding) =>
                          finding.severity === "critical" ||
                          finding.severity === "warning",
                      ).length,
                    )}
                  </p>
                </div>
              </div>
            ) : null)}
        </div>
      )}
      <Link
        to="/audits"
        search={{ store: store.id }}
        className="mt-5 flex min-h-11 items-center justify-center rounded-xl bg-primary px-4 text-sm font-semibold text-primary-foreground hover:opacity-90"
      >
        {audit ? c.viewReport : t("audits")}
      </Link>
    </section>
  )
}
