import { ListChecks } from "lucide-react"
import { useState } from "react"
import { useLanguage } from "@/components/LanguageProvider"

import type { PlanTask } from "@/lib/action-plan"

const copy = {
  ar: {
    title: "خطة عمل اليوم",
    intro: "مهام محددة من نتيجة الفحص الحالية، مرتبة حسب الأولوية.",
    open: "ابدأ خطة العمل",
    close: "إخفاء الخطة",
    reviewed: "تمت مراجعتها",
    review: "تمت المراجعة",
    progress: "مهام تمت مراجعتها",
    note: "علامات المراجعة مؤقتة في هذه الصفحة؛ لا تعني إصلاح المشكلة. أعد الفحص بعد التعديل للتحقق.",
    more: "راجع بقية الملاحظات في التقرير الكامل.",
    complete: "انتهت مراجعة مهام هذه الخطة. تحقق من التعديلات بإجراء فحص جديد.",
    technicalScope: "من الفحص الفني المحدد",
    productScope: "من عينة المنتجات المحفوظة",
  },
  en: {
    title: "Daily action plan",
    intro: "Focused tasks from the current report, ordered by priority.",
    open: "Start action plan",
    close: "Hide plan",
    reviewed: "Reviewed",
    review: "Mark reviewed",
    progress: "Tasks reviewed",
    note: "Review marks are temporary in this view, not proof of a fix. Run a new inspection after editing to verify.",
    more: "See remaining findings in the full report.",
    complete:
      "You reviewed this plan. Run a new inspection to verify your edits.",
    technicalScope: "From the selected technical audit",
    productScope: "From the saved product sample",
  },
} as const

export function ActionChecklist({
  tasks,
  scope,
}: {
  tasks: PlanTask[]
  scope: "technical" | "product"
}) {
  const { language } = useLanguage()
  const c = copy[language]
  const [open, setOpen] = useState(false)
  const [reviewed, setReviewed] = useState<string[]>([])
  if (!tasks.length) return null

  const done = tasks.filter((task) => reviewed.includes(task.target)).length
  const number = new Intl.NumberFormat(language)

  function toggleReview(target: string, checked: boolean) {
    setReviewed((current) =>
      checked
        ? Array.from(new Set([...current, target]))
        : current.filter((item) => item !== target),
    )
  }

  return (
    <section
      aria-label={c.title}
      className="rounded-2xl border border-primary/20 bg-gradient-to-br from-primary/10 via-card to-card p-5 shadow-sm"
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="mb-2 flex items-center gap-2 text-primary">
            <ListChecks className="size-5 shrink-0" />
            <h3 className="text-lg font-semibold">{c.title}</h3>
          </div>
          <p className="text-sm text-muted-foreground">{c.intro}</p>
          <p className="mt-1 text-xs font-medium text-primary">
            {scope === "technical" ? c.technicalScope : c.productScope}
          </p>
        </div>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((current) => !current)}
          className="min-h-11 rounded-xl bg-primary px-4 text-sm font-medium text-primary-foreground"
        >
          {open ? c.close : c.open}
        </button>
      </div>
      <div className="mt-4">
        <p className="text-xs font-medium" role="status">
          {c.progress}: {number.format(done)} / {number.format(tasks.length)}
        </p>
        <progress
          aria-label={c.progress}
          value={done}
          max={tasks.length}
          className="mt-2 h-2 w-full accent-primary"
        />
      </div>
      {open && (
        <div className="mt-4 space-y-3">
          <p className="text-xs leading-relaxed text-muted-foreground">
            {c.note}
          </p>
          <ol className="space-y-3">
            {tasks.map((task) => {
              const checked = reviewed.includes(task.target)
              return (
                <li className="rounded-xl border bg-card p-4" key={task.target}>
                  <label className="flex cursor-pointer items-start gap-3">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={(event) =>
                        toggleReview(task.target, event.target.checked)
                      }
                      className="mt-1 size-4 shrink-0 accent-primary"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block break-all font-medium">
                        {task.subject}
                      </span>
                      <span className="mt-1 block text-xs text-primary">
                        {checked ? c.reviewed : c.review}
                      </span>
                    </span>
                  </label>
                  <ul className="mt-3 space-y-3 border-t pt-3">
                    {task.actions.map((item) => (
                      <li key={item.code} className="text-sm">
                        <p className="font-medium">{item.title}</p>
                        <p className="mt-1 text-muted-foreground">
                          {item.action}
                        </p>
                        {item.destination && (
                          <p className="mt-1 text-xs text-muted-foreground">
                            {item.destination}
                          </p>
                        )}
                      </li>
                    ))}
                  </ul>
                </li>
              )
            })}
          </ol>
          <p className="text-xs text-muted-foreground">{c.more}</p>
          {done === tasks.length && (
            <p className="rounded-xl bg-primary/10 p-3 text-sm text-primary">
              {c.complete}
            </p>
          )}
        </div>
      )}
    </section>
  )
}
