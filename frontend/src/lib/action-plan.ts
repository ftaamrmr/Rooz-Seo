export type PlanCandidate = {
  target: string
  subject: string
  code: string
  priority: number
  title: string
  action: string
  destination?: string
}

export type PlanTask = {
  target: string
  subject: string
  actions: PlanCandidate[]
}

const MAX_TASKS = 3
const MAX_ACTIONS = 3

// Keep one task per affected page/product. Identify distinct findings before
// sorting, and never select more than three targets or actions per target.
export function selectPlanTasks(candidates: PlanCandidate[]): PlanTask[] {
  const targets = new Map<string, Map<string, PlanCandidate>>()
  for (const candidate of candidates) {
    const existing =
      targets.get(candidate.target) ?? new Map<string, PlanCandidate>()
    const previous = existing.get(candidate.code)
    if (!previous || candidate.priority < previous.priority) {
      existing.set(candidate.code, candidate)
    }
    targets.set(candidate.target, existing)
  }
  const tasks = Array.from(targets, ([target, findings]) => {
    const ordered = Array.from(findings.values()).sort(
      (a, b) => a.priority - b.priority || a.code.localeCompare(b.code),
    )
    return {
      target,
      subject: ordered[0].subject,
      actions: ordered.slice(0, MAX_ACTIONS),
      priority: ordered[0].priority,
      count: ordered.length,
    }
  })
  return tasks
    .sort(
      (a, b) =>
        a.priority - b.priority ||
        b.count - a.count ||
        a.target.localeCompare(b.target),
    )
    .slice(0, MAX_TASKS)
    .map(({ target, subject, actions }) => ({ target, subject, actions }))
}
