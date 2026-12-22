import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Download, PackageSearch } from "lucide-react"
import { ActionChecklist } from "@/components/Audits/ActionChecklist"
import { ProductSeoDraft } from "@/components/Audits/ProductSeoDraft"
import { useLanguage } from "@/components/LanguageProvider"
import { type PlanCandidate, selectPlanTasks } from "@/lib/action-plan"
import { ApiRequestError, apiRequest, type StoreSummary } from "@/lib/api"
import { sallaSeoGuide } from "@/lib/audit-report"
import { downloadCsv } from "@/lib/csv-export"

const copy = {
  ar: {
    heading: "فحص منتجات سلة",
    demo: "تجريبي — أول صفحة فقط",
    expanded: "تجريبي — حتى 60 منتجًا",
    pages: "الصفحات المقروءة",
    reportedPages: "إجمالي الصفحات المبلّغ عنه",
    boundedScope: "عينة متعددة الصفحات",
    allReportedScope: "قُرئت جميع الصفحات التي أبلغت عنها سلة في هذا الفحص",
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
    download: "تنزيل خطة المنتجات CSV",
    guide: "دليل تعديل حقول SEO في سلة",
    how: "افتح المنتج في لوحة سلة وعدّل الحقول المذكورة، ثم أعد الفحص للتحقق.",
    affected: "منتجات تحتاج مراجعة",
    findingCount: "ملاحظات مسجلة",
    name: "اسم المنتج",
    issue: "نوع الملاحظة",
    action: "الإجراء المقترح",
    scope: "نطاق الفحص",
    sampleScope: "عينة الصفحة الأولى فقط",
    recordedAt: "وقت آخر فحص ناجح",
    sampleCount: "عدد المنتجات المفحوصة",
    reportedCount: "إجمالي المنتجات المبلّغ عنه",
    dataQuality: "جودة البيانات",
    incompleteRecord: "بيانات غير مكتملة",
    incompleteAction: "راجع بيانات المنتج في سلة قبل إجراء أي تعديل.",
    incompleteIds: "عرض معرّفات المنتجات غير المكتملة",
    notFlagged: "لم يُعلَّم السجل كغير مكتمل",
    issueNames: {
      missing_description: "الوصف مفقود",
      missing_seo_title: "عنوان SEO مفقود",
      missing_seo_description: "وصف SEO مفقود",
      missing_image_alt: "نص بديل مفقود",
      duplicate_seo_title_on_page: "عنوان SEO متكرر في العينة",
      duplicate_seo_title_in_sample: "عنوان SEO متكرر في العينة",
    },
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
      duplicate_seo_title_in_sample:
        "ميّز عنوان SEO عن المنتجات الأخرى في هذه العينة.",
    },
  },
  en: {
    heading: "Salla product audit",
    demo: "Demo — first page only",
    expanded: "Demo — up to 60 products",
    pages: "Pages read",
    reportedPages: "Reported total pages",
    boundedScope: "Multi-page sample",
    allReportedScope:
      "All pages reported by Salla were read in this inspection",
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
    download: "Download product repair plan CSV",
    guide: "Salla SEO settings guide",
    how: "Open the product in Salla, edit the indicated fields, then inspect again to verify.",
    affected: "Products to review",
    findingCount: "Recorded findings",
    name: "Product name",
    issue: "Finding type",
    action: "Suggested action",
    scope: "Audit scope",
    sampleScope: "First-page sample only",
    recordedAt: "Last successful audit time",
    sampleCount: "Inspected products",
    reportedCount: "Reported total products",
    dataQuality: "Data quality",
    incompleteRecord: "Incomplete data",
    incompleteAction: "Review the product data in Salla before making changes.",
    incompleteIds: "View incomplete product IDs",
    notFlagged: "Not flagged as incomplete",
    issueNames: {
      missing_description: "Missing description",
      missing_seo_title: "Missing SEO title",
      missing_seo_description: "Missing SEO description",
      missing_image_alt: "Missing image alt text",
      duplicate_seo_title_on_page: "Duplicate SEO title in sample",
      duplicate_seo_title_in_sample: "Duplicate SEO title in sample",
    },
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
      duplicate_seo_title_in_sample:
        "Distinguish the SEO title from other products in this sample.",
    },
  },
} as const

type FindingCode = keyof typeof copy.en.codes
interface ProductSnapshot {
  ai_draft_enabled?: boolean
  page_limit?: number
  last_attempt_at: string | null
  last_success_at: string | null
  evidence: {
    scope: "first_page" | "bounded_pages"
    inspected_pages?: number
    total_pages?: number
    all_reported_pages_read?: boolean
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
  let scopeLabel: string = c.sampleScope
  if (evidence?.scope === "bounded_pages") {
    scopeLabel = evidence.all_reported_pages_read
      ? c.allReportedScope
      : c.boundedScope
  }
  const names = new Map(
    evidence?.product_names.map((p) => [p.product_id, p.name]),
  )
  const byProduct = new Map<
    string,
    NonNullable<ProductSnapshot["evidence"]>["findings"]
  >()
  for (const finding of evidence?.findings ?? []) {
    const existing = byProduct.get(finding.product_id)
    if (existing) existing.push(finding)
    else byProduct.set(finding.product_id, [finding])
  }
  const productGroups = [...byProduct.entries()].sort(
    (a, b) => b[1].length - a[1].length || a[0].localeCompare(b[0]),
  )
  const incomplete = new Set(evidence?.incomplete_product_ids ?? [])
  const subject = (id: string) =>
    names.has(id)
      ? `${names.get(id)} · ${c.product} ${id}`
      : `${c.product} ${id}`
  const candidates: PlanCandidate[] = (evidence?.findings ?? []).map(
    (finding) => ({
      target: finding.product_id,
      subject: subject(finding.product_id),
      code: finding.code,
      priority:
        finding.code === "missing_description" ||
        finding.code === "missing_seo_title" ||
        finding.code === "duplicate_seo_title_in_sample" ||
        finding.code === "duplicate_seo_title_on_page"
          ? 0
          : finding.code === "missing_seo_description"
            ? 1
            : 2,
      title: c.issueNames[finding.code] ?? c.incompleteRecord,
      action: c.codes[finding.code] ?? c.incompleteAction,
    }),
  )
  for (const id of incomplete) {
    candidates.push({
      target: id,
      subject: subject(id),
      code: "incomplete_record",
      priority: 3,
      title: c.incompleteRecord,
      action: c.incompleteAction,
    })
  }
  const tasks = selectPlanTasks(candidates)
  const number = new Intl.NumberFormat(language)

  function exportProductPlan() {
    if (!evidence) return
    const rows: (string | number)[][] = [
      [
        c.scope,
        c.recordedAt,
        c.sampleCount,
        c.reportedCount,
        c.pages,
        c.reportedPages,
        c.product,
        c.name,
        c.issue,
        c.action,
        c.count,
        c.dataQuality,
      ],
    ]
    for (const [productId, findings] of productGroups) {
      for (const finding of findings) {
        rows.push([
          scopeLabel,
          data.last_success_at ?? "",
          evidence.inspected_products,
          evidence.reported_total_products,
          evidence.inspected_pages ?? 1,
          evidence.total_pages ?? "",
          productId,
          names.get(productId) ?? "",
          c.issueNames[finding.code] ?? finding.code,
          c.codes[finding.code] ?? c.incompleteRecord,
          finding.affected_count,
          incomplete.has(productId) ? c.incompleteRecord : c.notFlagged,
        ])
      }
    }
    for (const productId of incomplete) {
      if (!byProduct.has(productId))
        rows.push([
          scopeLabel,
          data.last_success_at ?? "",
          evidence.inspected_products,
          evidence.reported_total_products,
          evidence.inspected_pages ?? 1,
          evidence.total_pages ?? "",
          productId,
          names.get(productId) ?? "",
          c.incompleteRecord,
          c.incompleteAction,
          "",
          c.incompleteRecord,
        ])
    }
    downloadCsv("rooz-seo-product-repair-plan.csv", rows)
  }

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
            {(data.page_limit ?? 1) > 1 ? c.expanded : c.demo}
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
      {data.last_success_at && tasks.length > 0 && (
        <div className="mt-4" hidden={report.isFetching}>
          <ActionChecklist
            tasks={tasks}
            scope="product"
            key={data.last_success_at}
          />
        </div>
      )}
      {data.ai_draft_enabled &&
        data.last_success_at &&
        evidence &&
        evidence.product_names.length > 0 && (
          <div className="mt-4" hidden={report.isFetching || sync.isPending}>
            <ProductSeoDraft
              key={`${path}:${data.last_success_at}`}
              path={path}
              products={evidence.product_names}
              onAccessChanged={() => {
                void queryClient.invalidateQueries({
                  queryKey: key,
                  exact: true,
                })
              }}
            />
          </div>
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
            <p className="mt-1 text-xs text-muted-foreground">
              {scopeLabel}
              {evidence.scope === "bounded_pages" &&
                (evidence.total_pages ?? 0) > 0 &&
                ` · ${c.pages}: ${number.format(evidence.inspected_pages ?? 1)} / ${number.format(evidence.total_pages ?? 0)}`}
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
            <div className="rounded-lg bg-muted p-3 text-sm">
              <p>
                {c.incomplete} {evidence.incomplete_product_ids.length}
              </p>
              <details className="mt-2">
                <summary className="cursor-pointer text-xs font-medium text-primary">
                  {c.incompleteIds}
                </summary>
                <p className="mt-2 text-xs text-muted-foreground">
                  {c.incompleteAction}
                </p>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {[...incomplete].map((productId) => (
                    <li
                      key={productId}
                      className="rounded-md border bg-card px-2 py-1 text-xs break-all"
                      dir="ltr"
                    >
                      {productId}
                    </li>
                  ))}
                </ul>
              </details>
            </div>
          )}
          <div className="grid grid-cols-2 gap-2">
            <div className="rounded-xl bg-accent p-3">
              <p className="text-xs text-accent-foreground">{c.affected}</p>
              <p className="mt-1 text-xl font-semibold tabular-nums">
                {number.format(productGroups.length)}
              </p>
            </div>
            <div className="rounded-xl bg-muted p-3">
              <p className="text-xs text-muted-foreground">{c.findingCount}</p>
              <p className="mt-1 text-xl font-semibold tabular-nums">
                {number.format(evidence.findings.length)}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="font-semibold">{c.fixes}</h3>
            {(productGroups.length > 0 || incomplete.size > 0) && (
              <button
                type="button"
                onClick={exportProductPlan}
                className="inline-flex min-h-10 items-center gap-2 rounded-xl border bg-accent px-3 text-sm font-medium text-accent-foreground"
              >
                <Download className="size-4 shrink-0" />
                {c.download}
              </button>
            )}
          </div>
          {(productGroups.length > 0 || incomplete.size > 0) && (
            <div className="rounded-lg border bg-background/50 p-3 text-sm text-muted-foreground">
              <p>{c.how}</p>
              <a
                className="mt-1 inline-block text-xs font-medium text-primary underline underline-offset-4"
                href={sallaSeoGuide}
                target="_blank"
                rel="noopener noreferrer"
              >
                {c.guide}
              </a>
            </div>
          )}
          {evidence.findings.length === 0 ? (
            <p className="text-sm text-muted-foreground">{c.noFindings}</p>
          ) : (
            <ul className="divide-y rounded-xl border">
              {productGroups.map(([productId, findings]) => (
                <li key={productId} className="space-y-2 p-4 text-sm">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="min-w-0 break-words font-semibold">
                      {names.get(productId) ?? `${c.product} ${productId}`}
                    </p>
                    <span className="rounded-full bg-muted px-2.5 py-1 text-xs text-muted-foreground">
                      {number.format(findings.length)} · {c.findingCount}
                    </span>
                  </div>
                  <ul className="space-y-2">
                    {findings.map((finding) => (
                      <li
                        key={finding.code}
                        className="flex items-start gap-2 rounded-lg bg-muted/60 p-3"
                      >
                        <span
                          aria-hidden="true"
                          className="mt-1.5 size-2 shrink-0 rounded-full bg-primary"
                        />
                        <div className="min-w-0">
                          <p className="text-muted-foreground">
                            {c.codes[finding.code] ?? c.incompleteRecord}
                          </p>
                          {finding.affected_count > 1 && (
                            <p className="mt-1 text-xs text-muted-foreground">
                              {c.count}: {finding.affected_count}
                            </p>
                          )}
                        </div>
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  )
}
