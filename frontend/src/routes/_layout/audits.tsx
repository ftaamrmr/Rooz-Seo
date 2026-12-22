import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  AlertCircle,
  CheckCircle2,
  Clock3,
  RefreshCw,
  ScanSearch,
  Store,
} from "lucide-react"
import { useState } from "react"
import type { AuditResultsPublic } from "@/client"
import { AuditComparison } from "@/components/Audits/AuditComparison"
import { AuditReport } from "@/components/Audits/AuditReport"
import { CompetitorBenchmarkPanel } from "@/components/Audits/CompetitorBenchmarkPanel"
import { ProductAuditPanel } from "@/components/Audits/ProductAuditPanel"
import { SearchOpportunityPanel } from "@/components/Audits/SearchOpportunityPanel"
import { useLanguage } from "@/components/LanguageProvider"
import { PlanUsage } from "@/components/Plans/PlanUsage"
import {
  ApiRequestError,
  apiRequest,
  type Collection,
  type StoreSummary,
} from "@/lib/api"
import {
  type AuditCapabilities,
  type AuditReservation,
  auditCopy,
  auditStatus,
  isActiveAudit,
} from "@/lib/audit-report"

const HISTORY_LIMIT = 20

export const Route = createFileRoute("/_layout/audits")({
  component: AuditsPage,
  validateSearch: (search: Record<string, unknown>): { store?: string } =>
    typeof search.store === "string" ? { store: search.store } : {},
  head: () => ({ meta: [{ title: "SEO Audits - Rooz SEO" }] }),
})

function AuditsPage() {
  const { t, language } = useLanguage()
  const c = auditCopy[language]
  const search = Route.useSearch()
  const navigate = Route.useNavigate()
  const stores = useQuery({
    queryKey: ["stores"],
    queryFn: () => apiRequest<Collection<StoreSummary>>("/stores"),
  })
  const selectedStore =
    stores.data?.data.find((store) => store.id === search.store) ??
    stores.data?.data[0]

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">{t("audits")}</h1>
        <p className="mt-2 text-muted-foreground">{c.description}</p>
      </header>
      {stores.isPending ? (
        <p
          role="status"
          className="rounded-2xl border bg-card p-6 text-muted-foreground"
        >
          {t("loading")}
        </p>
      ) : stores.isError ? (
        <div role="alert" className="rounded-2xl border bg-card p-6">
          <p>{t("networkError")}</p>
          <button
            type="button"
            className="mt-3 text-sm font-medium text-primary"
            onClick={() => stores.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      ) : !selectedStore ? (
        <section className="rounded-2xl border bg-card p-8 text-center">
          <Store className="mx-auto mb-4 size-10 text-primary" />
          <p className="text-muted-foreground">{c.noStore}</p>
          <Link
            to="/onboarding"
            className="mt-5 inline-flex rounded-xl bg-primary px-4 py-3 text-sm font-medium text-primary-foreground"
          >
            {t("addStore")}
          </Link>
        </section>
      ) : (
        <>
          <div className="max-w-md">
            <label
              className="mb-2 block text-sm font-medium"
              htmlFor="audit-store"
            >
              {c.chooseStore}
            </label>
            <select
              id="audit-store"
              value={selectedStore.id}
              onChange={(event) => {
                void navigate({
                  search: { store: event.target.value },
                  replace: true,
                })
              }}
              className="h-11 w-full rounded-xl border bg-background px-3 text-sm"
            >
              {stores.data.data.map((store) => (
                <option value={store.id} key={store.id}>
                  {store.name} — {store.domain}
                </option>
              ))}
            </select>
          </div>
          <PlanUsage accountId={selectedStore.account_id} />
          <AuditWorkspace store={selectedStore} key={selectedStore.id} />
          <ProductAuditPanel
            store={selectedStore}
            key={`products-${selectedStore.id}`}
          />
          <SearchOpportunityPanel
            store={selectedStore}
            key={`search-${selectedStore.account_id}-${selectedStore.id}`}
          />
          <CompetitorBenchmarkPanel
            store={selectedStore}
            key={`benchmark-${selectedStore.account_id}-${selectedStore.id}`}
          />
        </>
      )}
    </div>
  )
}

function AuditWorkspace({ store }: { store: StoreSummary }) {
  const { t, language } = useLanguage()
  const c = auditCopy[language]
  const queryClient = useQueryClient()
  const [historyPage, setHistoryPage] = useState(0)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [requestedLimit, setRequestedLimit] = useState(20)
  const [confirmCancel, setConfirmCancel] = useState<string | null>(null)
  const base = `/accounts/${store.account_id}/audit-reservations`
  const historyKey = ["audit-history", store.account_id, store.id]
  const capability = useQuery({
    queryKey: ["audit-capability", store.account_id, store.id],
    queryFn: () =>
      apiRequest<AuditCapabilities>(
        `/accounts/${store.account_id}/stores/${store.id}/audit-capabilities`,
      ),
  })
  const history = useQuery({
    queryKey: [...historyKey, historyPage],
    queryFn: () =>
      apiRequest<AuditReservation[]>(
        `${base}?store_id=${encodeURIComponent(store.id)}&skip=${historyPage * HISTORY_LIMIT}&limit=${HISTORY_LIMIT}`,
      ),
    retry: false,
    refetchInterval: (query) =>
      query.state.data?.some(isActiveAudit) ? 5000 : false,
  })
  const selected = history.isSuccess
    ? (history.data.find((audit) => audit.id === selectedId) ?? history.data[0])
    : undefined
  // Only compare to an older completed audit for the same selected store.
  // History is already scoped to this store and ordered newest first.
  const previous =
    selected?.status === "completed" && history.isSuccess
      ? history.data
          .slice(
            history.data.findIndex((audit) => audit.id === selected.id) + 1,
          )
          .find(
            (audit) =>
              audit.status === "completed" &&
              audit.store_id === store.id &&
              audit.account_id === store.account_id &&
              Date.parse(audit.created_at) < Date.parse(selected.created_at),
          )
      : undefined
  const results = useQuery({
    queryKey: ["audit-results", store.account_id, selected?.id],
    queryFn: () =>
      apiRequest<AuditResultsPublic>(`${base}/${selected?.id}/results`),
    enabled: Boolean(selected),
    retry: false,
    gcTime: 0,
    refetchOnMount: "always",
    refetchInterval: selected && isActiveAudit(selected) ? 5000 : false,
  })
  const maxPages = capability.data?.max_pages ?? 0
  const pageLimit = Math.max(1, Math.min(requestedLimit, maxPages || 1))
  const pageOptions = Array.from(
    new Set([1, 5, 10, 20, 50, pageLimit, maxPages]),
  )
    .filter((value) => value > 0 && value <= maxPages)
    .sort((a, b) => a - b)
  const create = useMutation({
    mutationFn: () =>
      apiRequest<AuditReservation>(base, {
        method: "POST",
        body: JSON.stringify({ store_id: store.id, page_limit: pageLimit }),
      }),
    retry: false,
    onSuccess: async (audit) => {
      setHistoryPage(0)
      setSelectedId(audit.id)
      void queryClient.invalidateQueries({
        queryKey: ["plan-usage", store.account_id],
      })
      await queryClient.invalidateQueries({ queryKey: historyKey })
    },
    onError: () => {
      void queryClient.invalidateQueries({ queryKey: historyKey })
      void capability.refetch()
    },
  })
  const cancel = useMutation({
    mutationFn: (auditId: string) =>
      apiRequest<AuditReservation>(`${base}/${auditId}`, { method: "DELETE" }),
    retry: false,
    onSettled: async () => {
      setConfirmCancel(null)
      void queryClient.invalidateQueries({
        queryKey: ["plan-usage", store.account_id],
      })
      await queryClient.invalidateQueries({ queryKey: historyKey })
      await queryClient.invalidateQueries({
        queryKey: ["audit-results", store.account_id],
      })
    },
  })
  const hasActiveRequest = history.data?.some(
    (audit) => audit.status === "reserved" || audit.status === "running",
  )
  const disabledReason = capability.data
    ? !capability.data.dispatch_enabled
      ? c.disabled
      : !capability.data.domain_approved
        ? c.unapproved
        : !capability.data.is_owner
          ? c.member
          : !capability.data.can_request
            ? c.planExcluded
            : null
    : null

  function requestError(error: Error) {
    if (error instanceof ApiRequestError) {
      if (error.status === 409 || error.status === 429) return c.quota
      if (error.status === 403 || error.status === 422) return c.rejected
      if (error.status === 503) return c.unavailable
    }
    return c.requestError
  }

  function refresh() {
    void capability.refetch()
    void history.refetch()
    if (selected) void results.refetch()
  }

  const date = new Intl.DateTimeFormat(language, {
    dateStyle: "medium",
    timeStyle: "short",
  })

  return (
    <div className="space-y-6">
      <section className="rounded-2xl border bg-card p-5 shadow-sm sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="mb-3 grid size-12 place-items-center rounded-2xl bg-primary/10 text-primary">
              <ScanSearch className="size-6" />
            </div>
            <h2 className="break-words text-2xl font-semibold">{store.name}</h2>
            <p
              className="mt-1 break-all text-sm text-muted-foreground"
              dir="ltr"
            >
              {store.domain}
            </p>
          </div>
          <button
            type="button"
            className="inline-flex items-center gap-2 rounded-xl border px-3 py-2 text-sm font-medium hover:bg-muted"
            onClick={refresh}
          >
            <RefreshCw className="size-4" /> {c.refresh}
          </button>
        </div>
        <div className="mt-5 flex flex-wrap items-end gap-3">
          <button
            type="button"
            disabled={
              !capability.data?.can_request ||
              capability.isError ||
              create.isPending ||
              Boolean(hasActiveRequest)
            }
            className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-primary px-5 font-medium text-primary-foreground disabled:cursor-not-allowed disabled:opacity-50"
            onClick={() => create.mutate()}
          >
            <ScanSearch className="size-4" />{" "}
            {create.isPending ? c.starting : c.start}
          </button>
        </div>
        {capability.data?.can_request && hasActiveRequest && (
          <p className="mt-2 text-xs text-muted-foreground">
            {c.activeRequest}
          </p>
        )}
        {capability.data?.can_request && (
          <details className="mt-3 rounded-xl border bg-background/50">
            <summary className="cursor-pointer px-4 py-3 text-sm font-medium text-muted-foreground">
              {c.advanced}
            </summary>
            <div className="border-t p-4">
              <label
                htmlFor="audit-limit"
                className="mb-1 block text-sm font-medium"
              >
                {c.pageLimit}
              </label>
              <select
                id="audit-limit"
                className="h-11 min-w-24 rounded-xl border bg-background px-3"
                value={pageLimit}
                onChange={(event) =>
                  setRequestedLimit(Number(event.target.value))
                }
              >
                {pageOptions.map((limit) => (
                  <option key={limit} value={limit}>
                    {limit}
                  </option>
                ))}
              </select>
              <p className="mt-2 text-xs text-muted-foreground">
                {c.pageLimitHint}
              </p>
            </div>
          </details>
        )}

        {capability.isPending && (
          <p role="status" className="mt-3 text-sm text-muted-foreground">
            {t("loading")}
          </p>
        )}
        {capability.isError ? (
          <p role="alert" className="mt-3 text-sm text-destructive">
            {t("networkError")}
          </p>
        ) : disabledReason ? (
          <p className="mt-3 flex items-start gap-2 rounded-lg bg-muted/70 p-3 text-sm text-muted-foreground">
            <AlertCircle className="mt-0.5 size-4 shrink-0" /> {disabledReason}
          </p>
        ) : null}
        {create.isError && (
          <p role="alert" className="mt-3 text-sm text-destructive">
            {requestError(create.error)}
          </p>
        )}
      </section>
      <div className="grid items-start gap-6 xl:grid-cols-[minmax(240px,0.85fr)_minmax(0,2fr)]">
        <section className="order-last overflow-hidden rounded-2xl border bg-card xl:order-first">
          <h2 className="border-b p-5 font-semibold">{c.history}</h2>
          {history.isPending ? (
            <p role="status" className="p-5 text-sm text-muted-foreground">
              {t("loading")}
            </p>
          ) : history.isError ? (
            <div role="alert" className="p-5 text-sm">
              <p>{t("networkError")}</p>
              <button
                type="button"
                className="mt-2 text-primary"
                onClick={() => history.refetch()}
              >
                {t("retry")}
              </button>
            </div>
          ) : history.data.length === 0 ? (
            <p className="p-5 text-sm text-muted-foreground">{c.noAudits}</p>
          ) : (
            <ul className="divide-y">
              {history.data.map((audit) => (
                <li key={audit.id}>
                  <button
                    type="button"
                    aria-pressed={selected?.id === audit.id}
                    className={`flex w-full items-start gap-3 p-4 text-start transition hover:bg-muted/50 ${selected?.id === audit.id ? "bg-primary/5" : ""}`}
                    onClick={() => {
                      setSelectedId(audit.id)
                      setConfirmCancel(null)
                      cancel.reset()
                    }}
                  >
                    {audit.status === "completed" ? (
                      <CheckCircle2 className="mt-1 size-5 shrink-0 text-primary" />
                    ) : (
                      <Clock3 className="mt-1 size-5 shrink-0 text-muted-foreground" />
                    )}
                    <span className="min-w-0">
                      <span className="block font-medium">
                        {auditStatus(audit, language)}
                      </span>
                      <span className="mt-1 block text-xs text-muted-foreground">
                        {date.format(new Date(audit.created_at))}
                      </span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          {(historyPage > 0 ||
            (history.data?.length ?? 0) >= HISTORY_LIMIT) && (
            <div className="flex justify-between gap-3 border-t p-3 text-sm">
              <button
                type="button"
                disabled={historyPage === 0 || history.isFetching}
                className="rounded-lg border px-3 py-2 disabled:opacity-40"
                onClick={() => {
                  setHistoryPage((page) => page - 1)
                  setSelectedId(null)
                }}
              >
                {c.previous}
              </button>
              <button
                type="button"
                disabled={
                  (history.data?.length ?? 0) < HISTORY_LIMIT ||
                  history.isFetching
                }
                className="rounded-lg border px-3 py-2 disabled:opacity-40"
                onClick={() => {
                  setHistoryPage((page) => page + 1)
                  setSelectedId(null)
                }}
              >
                {c.next}
              </button>
            </div>
          )}
        </section>
        <div className="order-first min-w-0 space-y-4 xl:order-last">
          {selected && (
            <>
              {selected.status === "reserved" && capability.data?.is_owner && (
                <button
                  type="button"
                  disabled={cancel.isPending}
                  className="rounded-xl border border-destructive/30 px-4 py-2 text-sm font-medium text-destructive disabled:opacity-50"
                  onClick={() => {
                    if (confirmCancel === selected.id)
                      cancel.mutate(selected.id)
                    else setConfirmCancel(selected.id)
                  }}
                >
                  {confirmCancel === selected.id
                    ? c.confirmCancel
                    : c.cancelAudit}
                </button>
              )}
              {cancel.isError && (
                <p role="alert" className="text-sm text-destructive">
                  {c.cancelFailed}
                </p>
              )}
              {results.isPending ? (
                <p
                  role="status"
                  className="rounded-2xl border bg-card p-6 text-muted-foreground"
                >
                  {t("loading")}
                </p>
              ) : results.isError ? (
                <div role="alert" className="rounded-2xl border bg-card p-5">
                  <p>{t("networkError")}</p>
                  <button
                    type="button"
                    className="mt-2 text-sm text-primary"
                    onClick={() => results.refetch()}
                  >
                    {t("retry")}
                  </button>
                </div>
              ) : results.data ? (
                <>
                  {previous &&
                    results.data.status === "completed" &&
                    results.data.reservation_id === selected.id && (
                      <AuditComparison
                        key={`${selected.id}:${previous.id}`}
                        current={results.data}
                        previous={previous}
                        accountId={store.account_id}
                      />
                    )}
                  <AuditReport key={selected.id} report={results.data} />
                </>
              ) : null}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
