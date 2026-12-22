import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { type FormEvent, useState } from "react"
import { useLanguage } from "@/components/LanguageProvider"
import { ApiRequestError, apiRequest } from "@/lib/api"

interface Plan {
  id: string
  name: string
  max_stores: number
  monthly_audits: number
  max_audit_pages: number
  max_concurrent_audits: number
}
interface AccountPlan {
  id: string
  name: string
  plan_id: string
}

const copy = {
  ar: {
    title: "إدارة باقات التجار",
    note: "تفعيل يدوي لحدود الاستخدام فقط. لا يُحصّل مبلغ ولا يُجدد اشتراكًا تلقائيًا.",
    create: "إنشاء باقة",
    id: "رمز الباقة (حروف إنجليزية صغيرة)",
    name: "اسم الباقة",
    stores: "حد المتاجر",
    audits: "الفحوص الشهرية",
    pages: "صفحات الفحص",
    concurrent: "الفحوص المتزامنة",
    account: "الحساب",
    target: "الباقة المطلوبة",
    choose: "اختر",
    apply: "تأكيد تغيير الباقة",
    conflict:
      "تعذر التغيير: قد يوجد فحص نشط، تجاوز لحد المتاجر، أو تغيير متزامن. حدّث القائمة وتحقق.",
    error: "لم تنجح العملية.",
    success: "تم حفظ التغيير.",
    next: "التالي",
    prev: "السابق",
  },
  en: {
    title: "Merchant plan management",
    note: "Manual usage entitlement only. No payment is collected and no subscription is automatically renewed.",
    create: "Create plan",
    id: "Plan code (lowercase English letters)",
    name: "Plan name",
    stores: "Store limit",
    audits: "Monthly audits",
    pages: "Pages per audit",
    concurrent: "Concurrent audits",
    account: "Account",
    target: "Target plan",
    choose: "Choose",
    apply: "Confirm plan change",
    conflict:
      "Change blocked: active audits, store limit or a concurrent change may prevent it. Refresh and check.",
    error: "The operation failed.",
    success: "Change saved.",
    next: "Next",
    prev: "Previous",
  },
} as const

const limit = 50
const inputClass = "h-10 w-full rounded-lg border bg-background px-3 text-sm"
const buttonClass =
  "rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"

export function PlanAdmin() {
  const { language, t } = useLanguage()
  const c = copy[language]
  const client = useQueryClient()
  const [page, setPage] = useState(0)
  const [accountId, setAccountId] = useState("")
  const [target, setTarget] = useState("")
  const plans = useQuery({
    queryKey: ["admin-plan-options"],
    queryFn: () => apiRequest<Plan[]>("/admin/plans"),
  })
  const accounts = useQuery({
    queryKey: ["admin-account-plans", page],
    queryFn: () =>
      apiRequest<AccountPlan[]>(
        `/admin/accounts?skip=${page * limit}&limit=${limit}`,
      ),
  })
  const account = accounts.data?.find((row) => row.id === accountId)
  const refresh = () => {
    void client.invalidateQueries({ queryKey: ["admin-plan-options"] })
    void client.invalidateQueries({ queryKey: ["admin-account-plans"] })
    void client.invalidateQueries({ queryKey: ["admin-overview"] })
    void client.invalidateQueries({ queryKey: ["accounts"] })
    void client.invalidateQueries({ queryKey: ["plan-usage"] })
    void client.invalidateQueries({ queryKey: ["audit-capability"] })
  }
  const create = useMutation({
    mutationFn: (plan: Plan) =>
      apiRequest<Plan>("/admin/plans", {
        method: "POST",
        body: JSON.stringify(plan),
      }),
    onSuccess: refresh,
  })
  const assign = useMutation({
    mutationFn: (input: { account: AccountPlan; plan: string }) =>
      apiRequest<AccountPlan>(`/admin/accounts/${input.account.id}/plan`, {
        method: "PUT",
        body: JSON.stringify({
          plan_id: input.plan,
          expected_plan_id: input.account.plan_id,
        }),
      }),
    onSuccess: () => {
      setTarget("")
      refresh()
    },
  })
  function handleCreate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    create.mutate({
      id: String(form.get("id")),
      name: String(form.get("name")),
      max_stores: Number(form.get("max_stores")),
      monthly_audits: Number(form.get("monthly_audits")),
      max_audit_pages: Number(form.get("max_audit_pages")),
      max_concurrent_audits: Number(form.get("max_concurrent_audits")),
    })
  }
  const error = assign.error ?? create.error
  const busy = create.isPending || assign.isPending
  return (
    <section className="space-y-5 rounded-2xl border bg-card p-5">
      <header>
        <h2 className="font-semibold">{c.title}</h2>
        <p className="mt-1 text-sm text-muted-foreground">{c.note}</p>
      </header>
      <form
        onSubmit={handleCreate}
        className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3"
      >
        <label className="space-y-1 text-sm">
          {c.id}
          <input
            className={inputClass}
            name="id"
            required
            maxLength={32}
            pattern="[a-z][a-z0-9\\-]{0,31}"
          />
        </label>
        <label className="space-y-1 text-sm">
          {c.name}
          <input className={inputClass} name="name" required maxLength={100} />
        </label>
        {(
          [
            ["max_stores", c.stores, 1, 100],
            ["monthly_audits", c.audits, 0, 10000],
            ["max_audit_pages", c.pages, 1, 10000],
            ["max_concurrent_audits", c.concurrent, 1, 100],
          ] as const
        ).map(([name, label, min, max]) => (
          <label key={name} className="space-y-1 text-sm">
            {label}
            <input
              className={inputClass}
              name={name}
              type="number"
              min={min}
              max={max}
              step={1}
              required
            />
          </label>
        ))}
        <button type="submit" className={buttonClass} disabled={busy}>
          {c.create}
        </button>
      </form>
      {accounts.isError || plans.isError ? (
        <p role="alert">
          {t("networkError")}{" "}
          <button type="button" className="underline" onClick={refresh}>
            {t("retry")}
          </button>
        </p>
      ) : accounts.isPending || plans.isPending ? (
        <p role="status">{t("loading")}</p>
      ) : (
        <div className="space-y-3 border-t pt-4">
          <div className="flex gap-3">
            <button
              type="button"
              disabled={page === 0 || busy}
              onClick={() => {
                setAccountId("")
                setTarget("")
                setPage((p) => p - 1)
              }}
              className="text-sm underline disabled:opacity-40"
            >
              {c.prev}
            </button>
            <button
              type="button"
              disabled={accounts.data.length < limit || busy}
              onClick={() => {
                setAccountId("")
                setTarget("")
                setPage((p) => p + 1)
              }}
              className="text-sm underline disabled:opacity-40"
            >
              {c.next}
            </button>
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="space-y-1 text-sm">
              {c.account}
              <select
                className={inputClass}
                value={accountId}
                disabled={busy}
                onChange={(e) => {
                  setAccountId(e.target.value)
                  setTarget("")
                  assign.reset()
                }}
              >
                <option value="">{c.choose}</option>
                {accounts.data.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.name} — {row.plan_id} ({row.id})
                  </option>
                ))}
              </select>
            </label>
            <label className="space-y-1 text-sm">
              {c.target}
              <select
                className={inputClass}
                value={target}
                disabled={!account || busy}
                onChange={(e) => setTarget(e.target.value)}
              >
                <option value="">{c.choose}</option>
                {plans.data.map((plan) => (
                  <option key={plan.id} value={plan.id}>
                    {plan.name} ({plan.id})
                  </option>
                ))}
              </select>
            </label>
          </div>
          <button
            type="button"
            className={buttonClass}
            disabled={!account || !target || target === account.plan_id || busy}
            onClick={() => {
              if (account && target) assign.mutate({ account, plan: target })
            }}
          >
            {c.apply}
          </button>
        </div>
      )}
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error instanceof ApiRequestError && error.status === 409
            ? c.conflict
            : c.error}
        </p>
      ) : (
        (assign.isSuccess || create.isSuccess) && (
          <p role="status" className="text-sm text-primary">
            {c.success}
          </p>
        )
      )}
    </section>
  )
}
