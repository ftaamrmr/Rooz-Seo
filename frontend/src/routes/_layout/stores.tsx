import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { Plus, Store as StoreIcon } from "lucide-react"

import { useLanguage } from "@/components/LanguageProvider"
import { apiRequest, type Collection, type StoreSummary } from "@/lib/api"

export const Route = createFileRoute("/_layout/stores")({
  component: StoresPage,
  head: () => ({ meta: [{ title: "My Stores - Rooz SEO" }] }),
})

function StoresPage() {
  const { t, language } = useLanguage()
  const stores = useQuery({
    queryKey: ["stores"],
    queryFn: () => apiRequest<Collection<StoreSummary>>("/stores"),
  })

  return (
    <div className="space-y-7">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">
            {t("stores")}
          </h1>
          <p className="mt-2 text-muted-foreground">{t("storesDescription")}</p>
        </div>
        <Link
          to="/onboarding"
          className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-primary px-4 text-sm font-medium text-primary-foreground"
        >
          <Plus className="size-4" />
          {t("addStore")}
        </Link>
      </div>

      {stores.isPending ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="h-32 animate-pulse rounded-2xl bg-muted" />
          <div className="h-32 animate-pulse rounded-2xl bg-muted" />
        </div>
      ) : stores.isError ? (
        <div className="rounded-2xl border border-destructive/30 bg-destructive/5 p-6">
          <p className="font-medium">{t("errorTitle")}</p>
          <p className="mt-1 text-sm text-muted-foreground">
            {t("networkError")}
          </p>
          <button
            type="button"
            className="mt-4 text-sm font-medium text-primary"
            onClick={() => stores.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      ) : stores.data.count === 0 ? (
        <div className="rounded-2xl border bg-card p-8 text-center">
          <StoreIcon className="mx-auto size-9 text-muted-foreground" />
          <p className="mt-4 text-muted-foreground">{t("noStoresYet")}</p>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {stores.data.data.map((store) => (
            <article
              key={store.id}
              className="rounded-2xl border bg-card p-5 shadow-sm transition hover:shadow-md"
            >
              <div className="flex items-start justify-between">
                <span className="grid size-11 place-items-center rounded-xl bg-primary/10 text-primary">
                  <StoreIcon className="size-5" />
                </span>
                <span className="rounded-full bg-muted px-3 py-1 text-xs font-medium">
                  {t("platformSalla")}
                </span>
              </div>
              <h2 className="mt-5 text-lg font-semibold">{store.name}</h2>
              <p className="mt-1 text-sm text-muted-foreground" dir="ltr">
                {store.domain}
              </p>
              <p className="mt-3 text-sm text-muted-foreground">
                {t(
                  store.crawl_approved_at
                    ? "approvalGranted"
                    : "approvalPending",
                )}
              </p>
              <div className="mt-5 border-t pt-4">
                <Link
                  to="/audits"
                  search={{ store: store.id }}
                  className="text-sm font-medium text-primary hover:underline"
                >
                  {t("openAudit")}
                </Link>
              </div>
            </article>
          ))}
        </div>
      )}
      <span className="sr-only">{language}</span>
    </div>
  )
}
