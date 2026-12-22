import { useQuery } from "@tanstack/react-query"
import { useLanguage } from "@/components/LanguageProvider"
import { apiRequest } from "@/lib/api"

interface Usage {
  plan_id: string
  plan_name: string
  stores_used: number
  stores_limit: number
  audits_used: number
  audits_limit: number
  audits_remaining: number
  active_audits: number
  concurrent_limit: number
  max_audit_pages: number
  period_end: string
}

const copy = {
  ar: {
    title: "باقتك الحالية",
    stores: "المتاجر المستخدمة",
    audits: "الفحوص المحجوزة هذا الشهر",
    remaining: "الفحوص المتبقية",
    reset: "تجدد حصة الفحوص (UTC)",
    note: "تُحسب جميع الطلبات المحجوزة، بما فيها الفاشلة والملغاة. تتشارك متاجر الحساب الحصة. هذه حدود الاستخدام، وليست حالة دفع.",
    unavailable: "تعذر تحميل حدود الباقة.",
  },
  en: {
    title: "Your current plan",
    stores: "Stores used",
    audits: "Audits reserved this month",
    remaining: "Audits remaining",
    reset: "Audit quota resets (UTC)",
    note: "All reservations count, including failed and cancelled requests. Stores share the account quota. These are usage limits, not payment status.",
    unavailable: "Plan usage could not be loaded.",
  },
} as const

export function PlanUsage({ accountId }: { accountId: string }) {
  const { language, t } = useLanguage()
  const c = copy[language]
  const query = useQuery({
    queryKey: ["plan-usage", accountId],
    queryFn: () => apiRequest<Usage>(`/accounts/${accountId}/plan-usage`),
    refetchInterval: 30_000,
  })
  const usage = query.data
  const number = new Intl.NumberFormat(language)
  return (
    <section className="rounded-2xl border bg-card p-5">
      <h2 className="font-semibold">{c.title}</h2>
      {query.isError ? (
        <div role="alert" className="mt-2 text-sm text-muted-foreground">
          {c.unavailable}{" "}
          <button
            type="button"
            className="text-primary underline"
            onClick={() => void query.refetch()}
          >
            {t("retry")}
          </button>
        </div>
      ) : !usage ? (
        <p role="status" className="mt-2 text-sm text-muted-foreground">
          {t("loading")}
        </p>
      ) : (
        <>
          <p className="mt-2 font-semibold text-primary">{usage.plan_name}</p>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            {[
              [
                c.stores,
                `${number.format(usage.stores_used)} / ${number.format(usage.stores_limit)}`,
              ],
              [
                c.audits,
                `${number.format(usage.audits_used)} / ${number.format(usage.audits_limit)}`,
              ],
              [c.remaining, number.format(usage.audits_remaining)],
            ].map(([label, value]) => (
              <div key={label} className="rounded-xl bg-muted/50 p-3">
                <p className="text-xs text-muted-foreground">{label}</p>
                <p className="mt-1 text-xl font-semibold" dir="ltr">
                  {value}
                </p>
              </div>
            ))}
          </div>
          <p className="mt-3 text-sm text-muted-foreground">
            {c.reset}:{" "}
            {new Intl.DateTimeFormat(language, {
              dateStyle: "medium",
              timeZone: "UTC",
            }).format(new Date(usage.period_end))}
          </p>
          <p className="mt-2 text-xs text-muted-foreground">{c.note}</p>
        </>
      )}
    </section>
  )
}
