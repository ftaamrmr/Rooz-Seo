import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowUpLeft,
  ArrowUpRight,
  Plus,
  Store as StoreIcon,
} from "lucide-react"
import { useLanguage } from "@/components/LanguageProvider"
import useAuth from "@/hooks/useAuth"
import {
  type AccountSummary,
  apiRequest,
  type Collection,
  type StoreSummary,
} from "@/lib/api"

export const Route = createFileRoute("/_layout/")({
  component: Dashboard,
  head: () => ({
    meta: [
      {
        title: "Dashboard - Rooz SEO",
      },
    ],
  }),
})

function Dashboard() {
  const { user: currentUser } = useAuth()
  const { t, language } = useLanguage()
  const accountsQuery = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Collection<AccountSummary>>("/accounts"),
  })
  const storesQuery = useQuery({
    queryKey: ["stores"],
    queryFn: () => apiRequest<Collection<StoreSummary>>("/stores"),
    enabled: Boolean(accountsQuery.data?.count),
  })
  const Arrow = language === "ar" ? ArrowUpLeft : ArrowUpRight

  return (
    <div className="space-y-8">
      <div className="flex flex-col justify-between gap-5 sm:flex-row sm:items-end">
        <div>
          <p className="mb-2 text-sm font-medium text-primary">
            {t("phaseOne")}
          </p>
          <h1 className="text-3xl font-semibold tracking-tight">
            {t("welcome")}, {currentUser?.full_name || currentUser?.email}
          </h1>
          <p className="mt-2 text-muted-foreground">
            {t("dashboardDescription")}
          </p>
        </div>
        <Link
          to="/onboarding"
          className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-primary px-4 text-sm font-medium text-primary-foreground shadow-sm transition hover:opacity-90"
        >
          <Plus className="size-4" />
          {t("addStore")}
        </Link>
      </div>

      {accountsQuery.isPending ? (
        <div className="h-28 animate-pulse rounded-2xl bg-muted" />
      ) : accountsQuery.isError ? (
        <section className="rounded-2xl border border-destructive/30 bg-destructive/5 p-6">
          <h2 className="font-semibold">{t("errorTitle")}</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            {t("networkError")}
          </p>
          <button
            type="button"
            className="mt-4 text-sm font-medium text-primary"
            onClick={() => accountsQuery.refetch()}
          >
            {t("retry")}
          </button>
        </section>
      ) : accountsQuery.data.count === 0 ? (
        <section className="overflow-hidden rounded-2xl border bg-card">
          <div className="grid gap-8 p-6 sm:grid-cols-[1.2fr_0.8fr] sm:p-10">
            <div className="flex flex-col items-start justify-center">
              <span className="mb-5 grid size-12 place-items-center rounded-2xl bg-primary/10 text-primary">
                <StoreIcon className="size-6" />
              </span>
              <h2 className="text-2xl font-semibold">{t("noStoresTitle")}</h2>
              <p className="mt-3 max-w-lg text-sm leading-6 text-muted-foreground">
                {t("noStoresDescription")}
              </p>
              <Link
                to="/onboarding"
                className="mt-6 inline-flex h-11 items-center gap-2 rounded-xl bg-primary px-4 text-sm font-medium text-primary-foreground"
              >
                {t("setupStore")}
                <Arrow className="size-4" />
              </Link>
            </div>
            <div className="flex min-h-56 items-center justify-center rounded-xl bg-gradient-to-br from-primary/10 via-primary/5 to-transparent p-8">
              <div className="grid size-36 place-items-center rounded-[2rem] border border-primary/15 bg-background shadow-xl shadow-primary/5">
                <div className="grid size-20 place-items-center rounded-3xl bg-primary text-primary-foreground">
                  <StoreIcon className="size-9" />
                </div>
              </div>
            </div>
          </div>
        </section>
      ) : (
        <>
          <section className="grid gap-4 sm:grid-cols-2">
            <div className="rounded-2xl border bg-card p-5">
              <p className="text-sm text-muted-foreground">
                {t("totalStores")}
              </p>
              <p className="mt-3 text-3xl font-semibold">
                {storesQuery.isPending ? "—" : (storesQuery.data?.count ?? 0)}
              </p>
            </div>
            <div className="rounded-2xl border bg-card p-5">
              <p className="text-sm text-muted-foreground">{t("platform")}</p>
              <p className="mt-3 text-3xl font-semibold">
                {t("platformSalla")}
              </p>
            </div>
          </section>
          <section className="rounded-2xl border bg-card">
            <div className="flex items-center justify-between border-b px-5 py-4">
              <h2 className="font-semibold">{t("latestActivity")}</h2>
              <span className="rounded-full bg-primary/10 px-2.5 py-1 text-xs font-medium text-primary">
                {t("phaseOne")}
              </span>
            </div>
            {storesQuery.isPending ? (
              <div className="space-y-3 p-5">
                <div className="h-12 animate-pulse rounded-lg bg-muted" />
                <div className="h-12 animate-pulse rounded-lg bg-muted" />
              </div>
            ) : storesQuery.isError ? (
              <p className="p-5 text-sm text-destructive">
                {t("networkError")}
              </p>
            ) : storesQuery.data.count === 0 ? (
              <p className="p-5 text-sm text-muted-foreground">
                {t("noStoresYet")}
              </p>
            ) : (
              <div className="divide-y">
                {storesQuery.data.data.map((store) => (
                  <div
                    className="flex items-center justify-between gap-4 px-5 py-4"
                    key={store.id}
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-muted">
                        <StoreIcon className="size-5 text-primary" />
                      </span>
                      <div className="min-w-0">
                        <p className="truncate font-medium">{store.name}</p>
                        <p className="truncate text-sm text-muted-foreground">
                          {store.domain}
                        </p>
                      </div>
                    </div>
                    <span className="rounded-full bg-amber-500/10 px-3 py-1 text-xs font-medium text-amber-700 dark:text-amber-300">
                      {t("auditUnavailable")}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
          <p className="text-sm text-muted-foreground">
            {t("phaseOneDescription")}
          </p>
        </>
      )}
    </div>
  )
}
