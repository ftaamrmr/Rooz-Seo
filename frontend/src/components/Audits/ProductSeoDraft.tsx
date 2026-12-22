import { useMutation } from "@tanstack/react-query"
import { Sparkles } from "lucide-react"
import { useState } from "react"
import { useLanguage } from "@/components/LanguageProvider"
import { ApiRequestError, apiRequest } from "@/lib/api"

const copy = {
  ar: {
    title: "مساعد وصف المنتج",
    intro:
      "أنشئ مسودة عربية أو إنجليزية من معلوماتك المؤكدة، ثم راجعها وانسخها إلى سلة.",
    product: "اختر المنتج",
    choose: "اختر من المنتجات المفحوصة",
    facts: "معلومات مؤكدة عن المنتج",
    placeholder: "مثال: المكونات، حجم العبوة، الاستخدام. اكتب الحقائق فقط.",
    consent:
      "أوافق على إرسال اسم المنتج والمعلومات أعلاه إلى Groq لإنشاء المسودة. لا تُدخل بيانات عملاء أو أسرارًا.",
    language: "لغة المسودة",
    generate: "أنشئ المسودة",
    pending: "جارٍ إنشاء المسودة...",
    limit: "خمس محاولات يوميًا، بفاصل دقيقة على الأقل.",
    quota: "بلغت حد المحاولات أو يجب الانتظار دقيقة.",
    error: "تعذر إنشاء المسودة. حاول لاحقًا.",
    review:
      "هذه مسودة آلية قد تحتوي أخطاء. تحقق من كل معلومة قبل نشرها. لن يعدّل Rooz SEO متجرك.",
    seoTitle: "عنوان SEO",
    meta: "الوصف التعريفي",
    description: "وصف المنتج",
    copy: "نسخ النص",
    copied: "تم النسخ",
    copyFailed: "لم يتم النسخ؛ حدد النص وانسخه يدويًا.",
  },
  en: {
    title: "Product copy assistant",
    intro:
      "Draft Arabic or English copy from confirmed facts, then review and copy it to Salla.",
    product: "Choose product",
    choose: "Choose an inspected product",
    facts: "Confirmed product facts",
    placeholder: "Example: ingredients, package size, usage. Enter facts only.",
    consent:
      "I agree to send the product name and these facts to Groq for drafting. Do not enter customer data or secrets.",
    language: "Draft language",
    generate: "Generate draft",
    pending: "Drafting...",
    limit: "Five attempts per day, at least one minute apart.",
    quota: "Attempt limit reached or one-minute cooldown applies.",
    error: "Could not create a draft. Try again later.",
    review:
      "AI drafts can contain errors. Verify every fact before publication. Rooz SEO will not change your store.",
    seoTitle: "SEO title",
    meta: "Meta description",
    description: "Product description",
    copy: "Copy text",
    copied: "Copied",
    copyFailed: "Copy failed; select and copy the text manually.",
  },
} as const

interface Draft {
  title: string
  meta_description: string
  description: string
}

const fieldClass =
  "w-full rounded-xl border bg-background px-3 py-2 text-sm text-foreground"

export function ProductSeoDraft({
  path,
  products,
  onAccessChanged,
}: {
  path: string
  products: { product_id: string; name: string }[]
  onAccessChanged: () => void
}) {
  const { language } = useLanguage()
  const c = copy[language]
  const [productId, setProductId] = useState("")
  const [facts, setFacts] = useState("")
  const [draftLanguage, setDraftLanguage] = useState(language)
  const [consent, setConsent] = useState(false)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [notice, setNotice] = useState("")
  const mutation = useMutation({
    mutationFn: () =>
      apiRequest<Draft>(`${path}/ai-draft`, {
        method: "POST",
        body: JSON.stringify({
          product_id: productId,
          facts: facts.trim(),
          language: draftLanguage,
          consent,
        }),
      }),
    retry: false,
    gcTime: 0,
    onSuccess: setDraft,
    onError: (error) => {
      setDraft(null)
      if (
        error instanceof ApiRequestError &&
        [404, 409].includes(error.status)
      ) {
        onAccessChanged()
      }
    },
  })

  function reset() {
    setDraft(null)
    setConsent(false)
    setNotice("")
    mutation.reset()
  }
  async function copyDraft(value: string) {
    try {
      await navigator.clipboard.writeText(value)
      setNotice(c.copied)
    } catch {
      setNotice(c.copyFailed)
    }
  }

  return (
    <section
      aria-label={c.title}
      className="space-y-3 rounded-xl border bg-card p-4"
    >
      <h3 className="flex items-center gap-2 font-semibold text-primary">
        <Sparkles className="size-5" aria-hidden="true" />
        {c.title}
      </h3>
      <p className="text-sm text-muted-foreground">{c.intro}</p>
      <form
        className="space-y-3"
        onSubmit={(event) => {
          event.preventDefault()
          if (!productId || !facts.trim() || !consent || mutation.isPending)
            return
          setDraft(null)
          setNotice("")
          mutation.mutate()
        }}
      >
        <fieldset disabled={mutation.isPending} className="space-y-3">
          <label className="grid gap-1 text-sm font-medium">
            {c.product}
            <select
              className={fieldClass}
              required
              value={productId}
              onChange={(event) => {
                reset()
                setProductId(event.target.value)
                setFacts("")
              }}
            >
              <option value="">{c.choose}</option>
              {products.map((product) => (
                <option key={product.product_id} value={product.product_id}>
                  {product.name} · {product.product_id}
                </option>
              ))}
            </select>
          </label>
          <label className="grid gap-1 text-sm font-medium">
            {c.facts}
            <textarea
              className={fieldClass}
              rows={3}
              value={facts}
              onChange={(event) => {
                reset()
                setFacts(event.target.value)
              }}
              maxLength={600}
              placeholder={c.placeholder}
              required
            />
            <span className="text-xs text-muted-foreground">
              {facts.length}/600
            </span>
          </label>
          <label className="grid gap-1 text-sm font-medium">
            {c.language}
            <select
              className={fieldClass}
              value={draftLanguage}
              onChange={(event) => {
                reset()
                setDraftLanguage(event.target.value === "ar" ? "ar" : "en")
              }}
            >
              <option value="ar">العربية</option>
              <option value="en">English</option>
            </select>
          </label>
          <label className="flex items-start gap-2 text-sm text-muted-foreground">
            <input
              type="checkbox"
              className="mt-1 size-4 shrink-0 accent-primary"
              required
              checked={consent}
              onChange={(event) => setConsent(event.target.checked)}
            />
            {c.consent}
          </label>
          <button
            type="submit"
            className="min-h-11 rounded-xl bg-primary px-4 font-medium text-primary-foreground disabled:opacity-50"
            disabled={
              !productId || !facts.trim() || !consent || mutation.isPending
            }
          >
            {mutation.isPending ? c.pending : c.generate}
          </button>
          <p className="text-xs text-muted-foreground">{c.limit}</p>
        </fieldset>
      </form>
      {mutation.isError && (
        <p role="alert" className="text-sm text-destructive">
          {mutation.error instanceof ApiRequestError &&
          mutation.error.status === 429
            ? c.quota
            : c.error}
        </p>
      )}
      {draft && (
        <div className="space-y-3 rounded-xl border bg-accent/40 p-3">
          <p className="text-sm font-medium">{c.review}</p>
          {(
            [
              ["title", c.seoTitle],
              ["meta_description", c.meta],
              ["description", c.description],
            ] as const
          ).map(([key, label]) => (
            <div key={key} className="space-y-1">
              <label className="grid gap-1 text-sm font-medium">
                {label}
                <textarea
                  className={fieldClass}
                  rows={key === "description" ? 5 : 2}
                  dir="auto"
                  aria-label={label}
                  value={draft[key]}
                  onChange={(event) => {
                    setNotice("")
                    setDraft({ ...draft, [key]: event.target.value })
                  }}
                />
              </label>
              <button
                type="button"
                className="rounded-lg border bg-card px-3 py-2 text-xs font-medium"
                aria-label={`${c.copy}: ${label}`}
                onClick={() => void copyDraft(draft[key])}
              >
                {c.copy}
              </button>
            </div>
          ))}
          {notice && (
            <p role="status" className="text-sm">
              {notice}
            </p>
          )}
        </div>
      )}
    </section>
  )
}
