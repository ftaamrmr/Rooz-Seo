import { useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { ArrowUpLeft, ArrowUpRight, Store as StoreIcon } from "lucide-react"
import { useState } from "react"

import { useLanguage } from "@/components/LanguageProvider"
import { type AccountSummary, apiRequest, type Collection } from "@/lib/api"

export const Route = createFileRoute("/_layout/onboarding")({
  component: OnboardingPage,
  head: () => ({ meta: [{ title: "Set up your store - Rooz SEO" }] }),
})

function OnboardingPage() {
  const { t, language } = useLanguage()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const accounts = useQuery({
    queryKey: ["accounts"],
    queryFn: () => apiRequest<Collection<AccountSummary>>("/accounts"),
  })
  const [accountName, setAccountName] = useState("")
  const [storeName, setStoreName] = useState("")
  const [domain, setDomain] = useState("")
  const [isSaving, setIsSaving] = useState(false)
  const [hasError, setHasError] = useState(false)
  const Arrow = language === "ar" ? ArrowUpLeft : ArrowUpRight
  const existingAccount = accounts.data?.data[0]

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (isSaving || !domain.trim()) return
    setIsSaving(true)
    setHasError(false)
    try {
      if (existingAccount) {
        await apiRequest(`/accounts/${existingAccount.id}/stores`, {
          method: "POST",
          body: JSON.stringify({
            name: storeName,
            domain,
            platform: "salla",
          }),
        })
      } else {
        await apiRequest("/accounts/onboard", {
          method: "POST",
          body: JSON.stringify({
            account_name: accountName,
            store_name: storeName,
            store_domain: domain,
            platform: "salla",
          }),
        })
      }
      await queryClient.invalidateQueries({ queryKey: ["accounts"] })
      await queryClient.invalidateQueries({ queryKey: ["stores"] })
      await navigate({ to: "/stores" })
    } catch {
      setHasError(true)
    } finally {
      setIsSaving(false)
    }
  }

  if (accounts.isPending) {
    return <div className="h-80 animate-pulse rounded-2xl bg-muted" />
  }
  if (accounts.isError) {
    return (
      <div className="rounded-2xl border border-destructive/30 bg-destructive/5 p-6">
        <p className="font-medium">{t("errorTitle")}</p>
        <p className="mt-1 text-sm text-muted-foreground">
          {t("networkError")}
        </p>
        <button
          type="button"
          className="mt-4 text-sm font-medium text-primary"
          onClick={() => accounts.refetch()}
        >
          {t("retry")}
        </button>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-3xl">
      <div className="mb-8">
        <span className="mb-4 grid size-12 place-items-center rounded-2xl bg-primary/10 text-primary">
          <StoreIcon className="size-6" />
        </span>
        <p className="text-sm font-medium text-primary">{t("phaseOne")}</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight">
          {t("createAccount")}
        </h1>
        <p className="mt-3 max-w-xl text-muted-foreground">
          {t("onboardingDescription")}
        </p>
      </div>

      <form
        onSubmit={submit}
        className="space-y-6 rounded-2xl border bg-card p-5 shadow-sm sm:p-8"
      >
        {!existingAccount && (
          <label className="block space-y-2">
            <span className="text-sm font-medium">{t("accountName")}</span>
            <input
              required
              maxLength={120}
              value={accountName}
              onChange={(event) => setAccountName(event.target.value)}
              className="h-11 w-full rounded-xl border bg-background px-3 outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15"
              autoComplete="organization"
            />
          </label>
        )}
        <label className="block space-y-2">
          <span className="text-sm font-medium">{t("storeName")}</span>
          <input
            required
            maxLength={120}
            value={storeName}
            onChange={(event) => setStoreName(event.target.value)}
            className="h-11 w-full rounded-xl border bg-background px-3 outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15"
            autoComplete="organization"
          />
        </label>
        <label className="block space-y-2">
          <span className="text-sm font-medium">{t("domain")}</span>
          <input
            required
            type="text"
            inputMode="url"
            dir="ltr"
            placeholder={t("domainHint")}
            maxLength={253}
            value={domain}
            onChange={(event) => setDomain(event.target.value)}
            className="h-11 w-full rounded-xl border bg-background px-3 text-left outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/15"
            autoComplete="url"
          />
        </label>
        <label className="block space-y-2">
          <span className="text-sm font-medium">{t("platform")}</span>
          <select
            value="salla"
            disabled
            className="h-11 w-full rounded-xl border bg-muted px-3 text-muted-foreground"
          >
            <option value="salla">{t("platformSalla")}</option>
          </select>
        </label>

        {hasError && (
          <p
            className="rounded-xl border border-destructive/25 bg-destructive/5 p-3 text-sm text-destructive"
            role="alert"
          >
            {t("onboardingError")}
          </p>
        )}
        <div className="flex flex-col-reverse gap-3 border-t pt-5 sm:flex-row sm:justify-end">
          <button
            type="button"
            onClick={() => navigate({ to: "/" })}
            className="h-11 rounded-xl border px-4 text-sm font-medium transition hover:bg-muted"
          >
            {t("cancel")}
          </button>
          <button
            type="submit"
            disabled={isSaving}
            className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-primary px-5 text-sm font-medium text-primary-foreground disabled:cursor-not-allowed disabled:opacity-60"
          >
            {isSaving ? t("saving") : t("continue")}
            {!isSaving && <Arrow className="size-4" />}
          </button>
        </div>
      </form>
    </div>
  )
}
