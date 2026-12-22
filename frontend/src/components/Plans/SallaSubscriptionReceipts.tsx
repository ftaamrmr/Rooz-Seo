import { useQuery } from "@tanstack/react-query"
import { useLanguage } from "@/components/LanguageProvider"
import { apiRequest } from "@/lib/api"

interface Receipt {
  merchant_id: string
  subscription_id: string
  event_type: string
  provider_created_at: string
  period_start: string
  period_end: string
  store_type: string
  has_conflict: boolean
  received_at: string
}

const copy = {
  ar: {
    title: "أحداث اشتراكات سلة التجريبية",
    detail:
      "آخر حدث موقّع لكل متجر تجريبي، للمراجعة فقط. لا يثبت الدفع أو يمنح باقة.",
    empty: "لا توجد أحداث تجريبية مستلمة.",
    merchant: "المتجر",
    subscription: "معرّف الاشتراك",
    time: "توقيت الحدث كما ورد من سلة",
    conflict: "تعارض في ترتيب الأحداث — يلزم التحقق",
    observed: "حدث مرصود",
    start: "بدء الاشتراك",
    renew: "تجديد الاشتراك",
    cancel: "إلغاء الاشتراك",
    expire: "انتهاء الاشتراك",
  },
  en: {
    title: "Salla demo subscription events",
    detail:
      "Latest signed event per demo store, for review only. This does not prove payment or grant a plan.",
    empty: "No demo events received.",
    merchant: "Merchant",
    subscription: "Subscription ID",
    time: "Provider event timestamp (as supplied)",
    conflict: "Event ordering conflict — verify manually",
    observed: "Observed event",
    start: "Subscription started",
    renew: "Subscription renewed",
    cancel: "Subscription cancelled",
    expire: "Subscription expired",
  },
} as const

export function SallaSubscriptionReceipts() {
  const { language, t } = useLanguage()
  const c = copy[language]
  const receipts = useQuery({
    queryKey: ["admin-salla-subscription-receipts"],
    queryFn: () => apiRequest<Receipt[]>("/admin/salla-subscription-receipts"),
  })
  const labels: Record<string, string> = {
    "app.subscription.started": c.start,
    "app.subscription.renewed": c.renew,
    "app.subscription.canceled": c.cancel,
    "app.subscription.expired": c.expire,
  }
  return (
    <section className="rounded-2xl border bg-card p-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold">{c.title}</h2>
          <p className="mt-1 text-sm text-muted-foreground">{c.detail}</p>
        </div>
        <button
          type="button"
          className="text-sm text-primary underline"
          onClick={() => void receipts.refetch()}
        >
          {t("retry")}
        </button>
      </div>
      {receipts.isPending ? (
        <p role="status" className="mt-4 text-sm">
          {t("loading")}
        </p>
      ) : receipts.isError ? (
        <p role="alert" className="mt-4 text-sm">
          {t("networkError")}
        </p>
      ) : receipts.data.length === 0 ? (
        <p className="mt-4 text-sm text-muted-foreground">{c.empty}</p>
      ) : (
        <ul className="mt-4 divide-y">
          {receipts.data.map((receipt) => (
            <li key={receipt.merchant_id} className="space-y-2 py-3">
              <p className="font-medium">
                {labels[receipt.event_type] ?? c.observed}
              </p>
              <p className="text-sm text-muted-foreground">
                {c.merchant}: {receipt.merchant_id} · {c.subscription}:{" "}
                {receipt.subscription_id}
              </p>
              <p className="text-xs text-muted-foreground">
                {c.time}: <span dir="ltr">{receipt.provider_created_at}</span>
              </p>
              {receipt.has_conflict && (
                <p className="text-sm font-medium text-destructive">
                  {c.conflict}
                </p>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
