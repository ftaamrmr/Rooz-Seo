import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { PackageSearch } from "lucide-react"
import { useLanguage } from "@/components/LanguageProvider"
import { ApiRequestError, apiRequest, type StoreSummary } from "@/lib/api"

const copy = {
  ar: {
    heading: "فحص منتجات سلة",
    demo: "تجريبي — أول صفحة فقط",
    description: "تحقق من أوصاف المنتجات وعناوينها وصورها. لن يُعدّل أي منتج.",
    start: "افحص المنتجات",
    again: "إعادة الفحص",
    running: "جارٍ فحص المنتجات...",
    noReport: "لم تُحفظ نتيجة فحص للمنتجات بعد.",
    inspected: "فُحص",
    of: "من أصل",
    reported: "منتجات (حسب سلة)",
    success: "آخر فحص ناجح",
    stale: "لم تُحدّث النتيجة في المحاولة الأخيرة. هذه نتيجة الفحص السابق.",
    incomplete: "منتجات ببيانات غير مكتملة:",
    fixes: "ما الذي يجب إصلاحه؟",
    noFindings: "لم يُكتشف خلل من الفحوص المتاحة في هذه العينة.",
    product: "معرّف المنتج",
    count: "العدد",
    quota: "بلغت حد الفحص التجريبي. حاول لاحقًا.",
    failed: "تعذر تحديث الفحص. يمكنك المحاولة لاحقًا.",
    codes: {
      missing_description: "أضف وصفًا واضحًا للمنتج.",
      missing_seo_title: "أضف عنوان SEO يصف المنتج بدقة.",
      missing_seo_description: "أضف وصفًا تعريفيًا يوضح قيمة المنتج.",
      missing_image_alt: "أضف نصوصًا بديلة وصفية للصور.",
      duplicate_seo_title_on_page:
        "ميّز عنوان SEO عن المنتجات الأخرى في هذه العينة.",
    },
  },
  en: {
    heading: "Salla product audit",
    demo: "Demo — first page only",
    description:
      "Check product descriptions, search titles and images. No products are modified.",
    start: "Inspect products",
    again: "Inspect again",
    running: "Inspecting products...",
    noReport: "No saved product audit yet.",
    inspected: "Inspected",
    of: "of",
    reported: "products (reported by Salla)",
    success: "Last successful inspection",
    stale:
      "The latest attempt did not update the report. Showing the previous result.",
    incomplete: "Incomplete product records:",
    fixes: "What should I fix?",
    noFindings: "The available checks found no issues in this sample.",
    product: "Product ID",
    count: "Count",
    quota: "The demo inspection limit has been reached. Try again later.",
    failed: "The inspection could not be refreshed. Try again later.",
    codes: {
      missing_description: "Add a clear product description.",
      missing_seo_title:
        "Add an SEO title that accurately describes the product.",
      missing_seo_description:
        "Add a meta description explaining the product's value.",
      missing_image_alt: "Add descriptive alternative text to product images.",
      duplicate_seo_title_on_page:
        "Distinguish the SEO title from other products in this sample.",
    },
  },
} as const

type FindingCode = keyof typeof copy.en.codes
interface ProductSnapshot {
  last_attempt_at: string | null
  last_success_at: string | null
  evidence: {
    scope: "first_page"
    inspected_products: number
    reported_total_products: number
    incomplete_product_ids: string[]
    findings: {
      product_id: string
      code: FindingCode
      affected_count: number
    }[]
    product_names: { product_id: string; name: string }[]
  } | null
}

/** Only appears after the server confirms access to a linked demo store. */
export function ProductAuditPanel({ store }: { store: StoreSummary }) {
  const { language, t } = useLanguage()
  const c = copy[language]
  const queryClient = useQueryClient()
  const path = `/salla/demo/accounts/${store.account_id}/stores/${store.id}/products`
  const key = ["demo-product-audit", store.account_id, store.id]
  const report = useQuery({
    queryKey: key,
    queryFn: () => apiRequest<ProductSnapshot>(path),
    retry: false,
    staleTime: 0,
    gcTime: 0,
    refetchOnMount: "always",
    refetchInterval: (query) =>
      query.state.data && !query.state.error ? 30_000 : false,
  })
  const sync = useMutation({
    mutationFn: async () => {
      // Read the result through the authorized GET, not the mutation cache.
      await apiRequest<ProductSnapshot>(`${path}/sync`, { method: "POST" })
    },
    retry: false,
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: key, exact: true })
    },
  })
  // Feature flags, current membership, expiry and revocation are enforced
  // server-side. Do not display cached results after an authorization failure.
  if (report.isError || !report.isSuccess) return null
  const data = report.data
  if (!data) return null
  const evidence = data.evidence
  const names = new Map(
    evidence?.product_names.map((p) => [p.product_id, p.name]),
  )
  const date = new Intl.DateTimeFormat(language, {
    dateStyle: "medium",
    timeStyle: "short",
  })
  const stale =
    data.last_success_at &&
    data.last_attempt_at &&
    new Date(data.last_attempt_at).getTime() >
      new Date(data.last_success_at).getTime()

  return (
    <section
      className="rounded-2xl border bg-card p-5 shadow-sm sm:p-6"
      aria-label={c.heading}
    >
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="mb-3 grid size-11 place-items-center rounded-xl bg-primary/10 text-primary">
            <PackageSearch className="size-5" />
          </div>
          <h2 className="text-lg font-semibold">{c.heading}</h2>
          <p className="mt-1 text-xs font-medium text-muted-foreground">
            {c.demo}
          </p>
          <p className="mt-2 text-sm text-muted-foreground">{c.description}</p>
        </div>
        <button
          type="button"
          disabled={sync.isPending || report.isFetching}
          className="inline-flex min-h-11 items-center justify-center rounded-xl bg-primary px-4 font-medium text-primary-foreground disabled:opacity-50"
          onClick={() => sync.mutate()}
        >
          {sync.isPending ? c.running : evidence ? c.again : c.start}
        </button>
      </div>
      {sync.isError && (
        <p role="alert" className="mt-3 text-sm text-destructive">
          {sync.error instanceof ApiRequestError && sync.error.status === 429
            ? c.quota
            : c.failed}
        </p>
      )}
      {report.isFetching ? (
        <p role="status" className="mt-4 text-sm text-muted-foreground">
          {t("loading")}
        </p>
      ) : !evidence ? (
        <p className="mt-4 text-sm text-muted-foreground">{c.noReport}</p>
      ) : (
        <div className="mt-5 space-y-4 border-t pt-4">
          <div>
            <p className="font-medium">
              {c.inspected} {evidence.inspected_products} {c.of}{" "}
              {evidence.reported_total_products} {c.reported}
            </p>
            {data.last_success_at && (
              <p className="mt-1 text-xs text-muted-foreground">
                {c.success}: {date.format(new Date(data.last_success_at))}
              </p>
            )}
            {stale && (
              <p role="status" className="mt-2 text-sm text-muted-foreground">
                {c.stale}
              </p>
            )}
          </div>
          {evidence.incomplete_product_ids.length > 0 && (
            <p className="rounded-lg bg-muted p-3 text-sm">
              {c.incomplete} {evidence.incomplete_product_ids.length}
            </p>
          )}
          <h3 className="font-semibold">{c.fixes}</h3>
          {evidence.findings.length === 0 ? (
            <p className="text-sm text-muted-foreground">{c.noFindings}</p>
          ) : (
            <ul className="divide-y rounded-xl border">
              {evidence.findings.map((finding) => (
                <li
                  key={`${finding.product_id}:${finding.code}`}
                  className="space-y-1 p-3 text-sm"
                >
                  <p className="break-words font-medium">
                    {names.get(finding.product_id) ??
                      `${c.product} ${finding.product_id}`}
                  </p>
                  <p className="text-muted-foreground">
                    {c.codes[finding.code]}
                  </p>
                  {finding.affected_count > 1 && (
                    <p className="text-xs text-muted-foreground">
                      {c.count}: {finding.affected_count}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
