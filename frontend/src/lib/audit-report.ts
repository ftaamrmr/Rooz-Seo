import type { AuditFindingPublic, AuditReservationPublic } from "@/client"
import type { Language } from "@/components/LanguageProvider"

export type AuditReservation = AuditReservationPublic & {
  execution_requested_at?: string | null
}

export type AuditCapabilities = {
  dispatch_enabled: boolean
  can_request: boolean
  domain_approved: boolean
  is_owner: boolean
  max_pages: number
  monthly_audits: number
}

export const auditCopy = {
  ar: {
    description: "افحص متجرك وتابع المشكلات الفنية التي تؤثر في ظهوره.",
    chooseStore: "المتجر",
    noStore: "أضف متجرًا لعرض تقاريره.",
    start: "ابدأ الفحص",
    activeRequest:
      "يوجد طلب فحص مسجل لهذا المتجر. انتظر اكتماله أو ألغِ الطلب المحجوز.",
    starting: "جارٍ إرسال الطلب…",
    refresh: "تحديث",
    history: "الفحوص السابقة",
    noAudits: "لم تُسجل فحوص لهذا المتجر بعد.",
    advanced: "خيارات الفحص المتقدمة",
    pageLimit: "الحد الأقصى للطلبات",
    pageLimitHint: "يشمل الصفحات وطلبات إعادة التوجيه.",
    disabled: "الفحص الآلي لم يُفعّل بعد. يمكنك استعراض التقارير المحفوظة.",
    unapproved: "يحتاج نطاق متجرك إلى موافقة الإدارة قبل الفحص.",
    member: "يمكن لمالك الحساب فقط طلب فحص جديد.",
    planExcluded: "خطتك الحالية لا تشمل الفحص.",
    quota: "وصلت إلى حصة الفحوص أو يوجد فحص آخر قيد التنفيذ.",
    rejected: "لم يُقبل طلب الفحص. تحقق من صلاحيات المتجر وحدود الخطة.",
    unavailable: "خدمة الفحص غير متاحة حاليًا.",
    requestError: "تعذر إرسال الطلب. تحقق من سجل الفحوص قبل المحاولة مرة أخرى.",
    cancelAudit: "إلغاء الفحص",
    confirmCancel: "تأكيد الإلغاء (لن تُسترد الحصة)",
    cancelFailed: "تعذر الإلغاء. ربما بدأ تنفيذ الفحص.",
    previous: "السابق",
    next: "التالي",
    review: "نتائج الفحص",
    pages: "صفحات مسجلة",
    findings: "ملاحظات",
    priority: "ملاحظات ذات أولوية",
    partial: "هذه النتائج جزئية أو غير مكتملة.",
    noPages: "لم تُسجل نتائج صفحات بعد.",
    noFindings: "لا توجد ملاحظات مسجلة للصفحات المفحوصة.",
    recommendations: "ماذا ينبغي أن أصلح؟",
    firstFix: "ابدأ بهذا الإصلاح",
    recommendationHint:
      "خطوات مقترحة وفق النتائج المسجلة، وليست ضمانًا للترتيب في البحث.",
    pageList: "الصفحات المفحوصة",
    status: "حالة HTTP",
    title: "العنوان",
    affected: "ملاحظات مرتبطة",
    unknown: "ملاحظة تحتاج مراجعة",
    unknownAction: "راجع الدليل وسلوك الصفحة قبل اتخاذ إجراء.",
    critical: "حرجة",
    warning: "تحتاج مراجعة",
    info: "معلومة",
    reserved: "محجوز (لم يُطلب التنفيذ)",
    queued: "بانتظار التنفيذ",
    running: "جارٍ الفحص",
    completed: "مكتمل",
    failed: "تعذر إكمال الفحص",
    cancelled: "ملغى",
    expired: "انتهت صلاحية الطلب",
    unknownStatus: "حالة غير معروفة",
    noTitle: "لا يوجد عنوان",
    details: "عرض الأدلة",
    pageError: "تعذر جلب الصفحة",
  },
  en: {
    description:
      "Inspect your store and track technical issues affecting visibility.",
    chooseStore: "Store",
    noStore: "Add a store to view its reports.",
    start: "Start audit",
    activeRequest:
      "This store has an active request. Wait for it to finish or cancel the reservation.",
    starting: "Submitting…",
    refresh: "Refresh",
    history: "Audit history",
    noAudits: "No audits recorded for this store yet.",
    advanced: "Advanced audit options",
    pageLimit: "Maximum requests",
    pageLimitHint: "Includes pages and redirect requests.",
    disabled:
      "Automated auditing is not enabled yet. Saved reports are available.",
    unapproved:
      "Your store domain needs administrator approval before auditing.",
    member: "Only an account owner can request a new audit.",
    planExcluded: "Your current plan does not include audits.",
    quota: "Your audit allowance or concurrent audit limit has been reached.",
    rejected:
      "The audit request was rejected. Check store approval and plan limits.",
    unavailable: "Auditing is currently unavailable.",
    requestError:
      "Could not submit the request. Check audit history before retrying.",
    cancelAudit: "Cancel audit",
    confirmCancel: "Confirm cancellation (allowance is not refunded)",
    cancelFailed: "Could not cancel. The audit may have already started.",
    previous: "Previous",
    next: "Next",
    review: "Audit results",
    pages: "Recorded pages",
    findings: "Findings",
    priority: "Priority findings",
    partial: "These results are partial or incomplete.",
    noPages: "No page results have been recorded yet.",
    noFindings: "No findings were recorded for the inspected pages.",
    recommendations: "What should I fix?",
    firstFix: "Start with this fix",
    recommendationHint:
      "Suggested steps based on recorded evidence, not a ranking guarantee.",
    pageList: "Inspected pages",
    status: "HTTP status",
    title: "Title",
    affected: "Related findings",
    unknown: "Finding to review",
    unknownAction:
      "Review the evidence and page behavior before taking action.",
    critical: "Critical",
    warning: "Needs review",
    info: "Information",
    reserved: "Reserved (execution not requested)",
    queued: "Awaiting execution",
    running: "Running",
    completed: "Completed",
    failed: "Audit could not complete",
    cancelled: "Cancelled",
    expired: "Request expired",
    unknownStatus: "Unknown status",
    noTitle: "No title",
    details: "Show evidence",
    pageError: "Page fetch failed",
  },
} as const

type FindingAdvice = Record<Language, { title: string; action: string }>

const advice: Partial<Record<string, FindingAdvice>> = {
  page_fetch_failed: {
    ar: {
      title: "تعذر تحميل الصفحة",
      action:
        "تحقق من توفر الصفحة واستجابتها للطلبات العامة. لا تفتح نطاقات غير معتمدة.",
    },
    en: {
      title: "Page fetch failed",
      action:
        "Check that the page is publicly reachable and responds normally. Do not allow unapproved domains.",
    },
  },
  http_error: {
    ar: {
      title: "رابط يعيد خطأ HTTP",
      action:
        "تحقق من وجود الصفحة. أصلح الروابط الداخلية أو وجّه الرابط إلى صفحة بديلة مناسبة إذا كانت الصفحة قد نُقلت.",
    },
    en: {
      title: "HTTP error",
      action:
        "Check the page exists. Fix internal links or redirect to a relevant replacement if it has moved.",
    },
  },
  title_missing: {
    ar: {
      title: "عنوان الصفحة مفقود",
      action: "أضف عنوان SEO فريدًا يصف محتوى الصفحة بوضوح.",
    },
    en: {
      title: "Missing page title",
      action: "Add a unique SEO title that clearly describes the page.",
    },
  },
  title_short: {
    ar: {
      title: "عنوان قصير",
      action:
        "راجع العنوان وأضف تفاصيل مفيدة عند الحاجة، دون حشو الكلمات المفتاحية.",
    },
    en: {
      title: "Short title",
      action:
        "Check whether the title needs more useful context without keyword stuffing.",
    },
  },
  title_long: {
    ar: {
      title: "عنوان طويل",
      action: "اختصر العنوان مع الحفاظ على المعنى والعبارة الأهم.",
    },
    en: {
      title: "Long title",
      action:
        "Shorten the title while preserving its meaning and most important terms.",
    },
  },
  meta_description_missing: {
    ar: {
      title: "وصف الميتا مفقود",
      action: "اكتب وصفًا فريدًا ومفيدًا يوضح ما سيجده الزائر في الصفحة.",
    },
    en: {
      title: "Missing meta description",
      action: "Write a unique, useful description of what visitors will find.",
    },
  },
  meta_description_length: {
    ar: {
      title: "طول وصف الميتا",
      action:
        "راجع الوصف ليكون واضحًا ومقنعًا؛ طول الوصف مؤشر إرشادي وليس شرط ترتيب.",
    },
    en: {
      title: "Meta description length",
      action:
        "Make the description concise and useful; length is a review heuristic, not a ranking requirement.",
    },
  },
  h1_missing: {
    ar: {
      title: "العنوان الرئيسي H1 مفقود",
      action: "أضف عنوانًا رئيسيًا واضحًا يصف محتوى الصفحة.",
    },
    en: {
      title: "Missing H1",
      action: "Add a clear main heading that describes the page content.",
    },
  },
  h1_multiple: {
    ar: {
      title: "تعدد العناوين H1",
      action:
        "راجع بنية العناوين لتكون منطقية وسهلة القراءة. تعدد H1 ليس خطأ مؤكدًا بحد ذاته.",
    },
    en: {
      title: "Multiple H1 headings",
      action:
        "Review heading hierarchy for clarity. Multiple H1s are not automatically an error.",
    },
  },
  canonical_missing: {
    ar: {
      title: "الرابط الأساسي Canonical مفقود",
      action:
        "تحقق من حاجة الصفحة إلى رابط أساسي يعرّف النسخة المفضلة، خصوصًا مع الصفحات المتشابهة.",
    },
    en: {
      title: "Missing canonical",
      action:
        "Check whether a canonical tag is useful, especially for duplicate or similar pages.",
    },
  },
  canonical_out_of_scope: {
    ar: {
      title: "الرابط الأساسي خارج النطاق المعتمد",
      action:
        "تحقق من أن رابط Canonical الخارجي مقصود وصحيح وأنه يشير إلى النسخة المفضلة.",
    },
    en: {
      title: "Canonical outside approved domain",
      action:
        "Verify the external canonical is intentional and identifies the preferred page.",
    },
  },
  canonical_mismatch: {
    ar: {
      title: "الرابط الأساسي يشير إلى صفحة أخرى",
      action:
        "تأكد من أن الصفحة الأخرى هي النسخة المفضلة بالفعل قبل تعديل Canonical.",
    },
    en: {
      title: "Canonical points to another page",
      action:
        "Confirm that the other page is the intended preferred version before changing the tag.",
    },
  },
  json_ld_invalid: {
    ar: {
      title: "خطأ في صياغة JSON-LD",
      action:
        "اطلب من مطوّر القالب تصحيح صياغة البيانات المنظمة. هذا فحص لصحة JSON فقط، وليس تأكيدًا لأهلية النتائج المنسقة أو ظهور الذكاء الاصطناعي.",
    },
    en: {
      title: "Invalid JSON-LD syntax",
      action:
        "Ask your theme developer to correct the structured data syntax. This checks JSON syntax only, not rich result eligibility or AI visibility.",
    },
  },
  json_ld_unchecked: {
    ar: {
      title: "بيانات JSON-LD تحتاج مراجعة",
      action:
        "بعض الكتل لم تُفحص بسبب حدود التحليل أو عدم اكتمالها أو كونها خارجية. راجعها دون اعتبارها أخطاء مؤكدة.",
    },
    en: {
      title: "JSON-LD needs review",
      action:
        "Some blocks were not checked because of analysis limits, incomplete markup, or external sources. Review them without assuming they are invalid.",
    },
  },
  geo_googlebot_noindex: {
    ar: {
      title: "تعليمة noindex مخصصة لـ Googlebot",
      action:
        "تحقق من أن استبعاد الصفحة من Google مقصود. أبقِ القيود على صفحات السلة والحساب والصفحات الخاصة.",
    },
    en: {
      title: "Googlebot-specific noindex",
      action:
        "Confirm exclusion from Google is intentional. Preserve restrictions on cart, account and private pages.",
    },
  },
  geo_snippet_blocked: {
    ar: {
      title: "عرض المقتطف النصي مقيّد",
      action:
        "راجع تعليمة nosnippet أو max-snippet:0 مع مطوّر القالب. لا تغيّر قيود الخصوصية أو سياسة النشر دون موافقة صاحب المتجر.",
    },
    en: {
      title: "Text snippet restricted",
      action:
        "Review nosnippet or max-snippet:0 with your theme developer. Preserve privacy and publication choices unless the owner approves a change.",
    },
  },
  geo_data_nosnippet: {
    ar: {
      title: "أجزاء من الصفحة تحمل data-nosnippet",
      action:
        "تحقق من أن أجزاء المحتوى التي لا تريد عرضها في المقتطفات محددة عمدًا؛ لا تزل التعليمة عشوائيًا.",
    },
    en: {
      title: "Page elements have data-nosnippet",
      action:
        "Check that content excluded from snippets is identified intentionally; do not remove the attribute blindly.",
    },
  },
  geo_product_name_review: {
    ar: {
      title: "مراجعة اسم المنتج في البيانات المنظمة",
      action:
        "افحص تعريف Product للتأكد من أن الاسم الصحيح موجود ويطابق محتوى الصفحة. لم يتم توسيع السياق أو الأسماء المستعارة.",
    },
    en: {
      title: "Review product name in structured data",
      action:
        "Check that the actual product name is represented and matches the page. Context and aliases were not expanded.",
    },
  },
  geo_product_description_review: {
    ar: {
      title: "مراجعة وصف المنتج في البيانات المنظمة",
      action:
        "راجع حقل الوصف المناسب في تعريف Product، مع التأكد من أنه يطابق الحقائق الظاهرة في الصفحة؛ هذا ليس شرطًا للظهور في الذكاء الاصطناعي.",
    },
    en: {
      title: "Review product description in structured data",
      action:
        "Review the relevant description field in the Product declaration for consistency with visible facts. This is not an AI visibility requirement.",
    },
  },
  robots_noindex: {
    ar: {
      title: "الصفحة تحمل noindex",
      action:
        "تحقق مما إذا كان منع الفهرسة مقصودًا، مثل صفحة السلة. لا تزيله عن الصفحات التي يجب عدم فهرستها.",
    },
    en: {
      title: "Page has noindex",
      action:
        "Confirm whether exclusion is intentional, such as for the cart. Do not remove it from pages intended to stay unindexed.",
    },
  },
}

export function auditStatus(
  reservation: Pick<AuditReservation, "status" | "execution_requested_at">,
  language: Language,
): string {
  const c = auditCopy[language]
  switch (reservation.status) {
    case "reserved":
      return reservation.execution_requested_at ? c.queued : c.reserved
    case "running":
      return c.running
    case "completed":
      return c.completed
    case "failed":
      return c.failed
    case "cancelled":
      return c.cancelled
    case "expired":
      return c.expired
    default:
      return c.unknownStatus
  }
}

export function isActiveAudit(audit: AuditReservation): boolean {
  return (
    audit.status === "running" ||
    (audit.status === "reserved" && Boolean(audit.execution_requested_at))
  )
}

export function findingAdvice(code: string, language: Language) {
  return (
    advice[code]?.[language] ?? {
      title: auditCopy[language].unknown,
      action: auditCopy[language].unknownAction,
    }
  )
}

const priority: Record<string, number> = { critical: 0, warning: 1, info: 2 }

export function groupFindings(findings: AuditFindingPublic[]) {
  const groups = new Map<
    string,
    { code: string; severity: string; findings: AuditFindingPublic[] }
  >()
  for (const finding of findings) {
    const key = `${finding.severity}:${finding.code}`
    const group = groups.get(key)
    if (group) group.findings.push(finding)
    else
      groups.set(key, {
        code: finding.code,
        severity: finding.severity,
        findings: [finding],
      })
  }
  return Array.from(groups.values()).sort(
    (a, b) =>
      (priority[a.severity] ?? 3) - (priority[b.severity] ?? 3) ||
      b.findings.length - a.findings.length ||
      a.code.localeCompare(b.code),
  )
}

// Guidance describes where to investigate, not an automatic edit or a confirmed root cause.
const destinations = {
  ar: {
    seo: "إعدادات تحسين محركات البحث للصفحة المعنية في سلة (المنتج أو التصنيف أو الصفحة).",
    content: "محتوى الصفحة أو القالب، بحسب موضع العنوان الرئيسي.",
    links: "روابط المتجر؛ تواصل مع دعم سلة إذا استمر تعذر الوصول.",
    technical:
      "مراجعة فنية مع دعم سلة أو مطوّر القالب قبل تغيير إعدادات الفهرسة.",
    review: "راجع الدليل مع المسؤول عن محتوى المتجر أو الدعم الفني.",
  },
  en: {
    seo: "SEO settings for the affected page in Salla (product, category or page).",
    content:
      "Page content or theme, depending on where the main heading is rendered.",
    links: "Store links; contact Salla support if the access problem persists.",
    technical:
      "Technical review with Salla support or your theme developer before changing indexing settings.",
    review:
      "Review the evidence with the store content manager or technical support.",
  },
} as const

export function findingDestination(code: string, language: Language) {
  const d = destinations[language]
  if (
    [
      "title_missing",
      "title_short",
      "title_long",
      "meta_description_missing",
      "meta_description_length",
    ].includes(code)
  )
    return d.seo
  if (["h1_missing", "h1_multiple"].includes(code)) return d.content
  if (["page_fetch_failed", "http_error"].includes(code)) return d.links
  if (
    [
      "canonical_missing",
      "canonical_out_of_scope",
      "canonical_mismatch",
      "robots_noindex",
      "json_ld_invalid",
      "json_ld_unchecked",
      "geo_googlebot_noindex",
      "geo_snippet_blocked",
      "geo_data_nosnippet",
      "geo_product_name_review",
      "geo_product_description_review",
    ].includes(code)
  )
    return d.technical
  return d.review
}

// Official Salla help article for the platform's built-in SEO editing tools.
export const sallaSeoGuide =
  "https://help.salla.sa/article/%D8%AA%D8%AD%D8%B3%D9%8A%D9%86-%D8%B8%D9%87%D9%88%D8%B1-%D9%85%D8%AA%D8%AC%D8%B1%D9%83-%D8%B9%D9%84%D9%89-%D9%85%D8%AD%D8%B1%D9%83%D8%A7%D8%AA-%D8%A7%D9%84%D8%A8%D8%AD%D8%AB-seo/oi134aj2ud6ts12ysumrm5za"
