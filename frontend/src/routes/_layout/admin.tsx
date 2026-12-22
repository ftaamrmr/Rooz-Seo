import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, redirect } from "@tanstack/react-router"
import { Suspense } from "react"

import { type UserPublic, UsersService } from "@/client"
import AddUser from "@/components/Admin/AddUser"
import { columns, type UserTableData } from "@/components/Admin/columns"
import { DataTable } from "@/components/Common/DataTable"
import { type TranslationKey, useLanguage } from "@/components/LanguageProvider"
import PendingUsers from "@/components/Pending/PendingUsers"
import { PlanAdmin } from "@/components/Plans/PlanAdmin"
import { SallaSubscriptionReceipts } from "@/components/Plans/SallaSubscriptionReceipts"
import useAuth from "@/hooks/useAuth"
import { apiRequest } from "@/lib/api"

function getUsersQueryOptions() {
  return {
    queryFn: async () =>
      (await UsersService.readUsers({ query: { skip: 0, limit: 100 } })).data,
    queryKey: ["users"],
  }
}

export const Route = createFileRoute("/_layout/admin")({
  component: Admin,
  beforeLoad: async () => {
    const { data: user } = await UsersService.readUserMe()
    if (!user.is_superuser) {
      throw redirect({
        to: "/",
      })
    }
  },
  head: () => ({
    meta: [
      {
        title: "Admin - Rooz SEO",
      },
    ],
  }),
})

function UsersTableContent() {
  const { user: currentUser } = useAuth()
  const { data: users } = useSuspenseQuery(getUsersQueryOptions())

  const tableData: UserTableData[] = users.data.map((user: UserPublic) => ({
    ...user,
    isCurrentUser: currentUser?.id === user.id,
  }))

  return <DataTable columns={columns} data={tableData} />
}

function UsersTable() {
  return (
    <Suspense fallback={<PendingUsers />}>
      <UsersTableContent />
    </Suspense>
  )
}

function Admin() {
  const { t } = useLanguage()
  const records = useQuery({
    queryKey: ["admin-overview"],
    queryFn: async () => {
      const [stores, plans, jobs, errors, auditLogs] = await Promise.all([
        apiRequest<Record<string, unknown>[]>("/admin/stores"),
        apiRequest<Record<string, unknown>[]>("/admin/plans"),
        apiRequest<Record<string, unknown>[]>("/admin/jobs"),
        apiRequest<Record<string, unknown>[]>("/admin/errors"),
        apiRequest<Record<string, unknown>[]>("/admin/audit-logs"),
      ])
      return { stores, plans, jobs, errors, auditLogs }
    },
  })
  if (records.isPending) {
    return <div className="h-80 animate-pulse rounded-2xl bg-muted" />
  }
  if (records.isError) {
    return (
      <section className="rounded-2xl border border-destructive/30 bg-destructive/5 p-6">
        <h1 className="font-semibold">{t("errorTitle")}</h1>
        <p className="mt-1 text-sm text-muted-foreground">
          {t("networkError")}
        </p>
        <button
          type="button"
          className="mt-4 text-sm font-medium text-primary"
          onClick={() => records.refetch()}
        >
          {t("retry")}
        </button>
      </section>
    )
  }
  const summary: { label: TranslationKey; count: number }[] = [
    { label: "stores", count: records.data.stores.length },
    { label: "plans", count: records.data.plans.length },
    { label: "jobs", count: records.data.jobs.length },
    { label: "errors", count: records.data.errors.length },
    { label: "auditLogs", count: records.data.auditLogs.length },
  ]

  return (
    <div className="flex flex-col gap-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-3xl font-semibold tracking-tight">
            {t("platformAdmin")}
          </h1>
          <p className="mt-2 text-muted-foreground">{t("adminDescription")}</p>
        </div>
        <AddUser />
      </div>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-5">
        {summary.map(({ label, count }) => (
          <div className="rounded-2xl border bg-card p-4" key={label}>
            <p className="text-sm text-muted-foreground">{t(label)}</p>
            <p className="mt-2 text-2xl font-semibold">{count}</p>
          </div>
        ))}
      </div>
      <UsersTable />
      <PlanAdmin />
      <SallaSubscriptionReceipts />
      <div className="grid gap-4 xl:grid-cols-2">
        <AdminRecords title={t("stores")} records={records.data.stores} />
        <AdminRecords title={t("plans")} records={records.data.plans} />
        <AdminRecords title={t("jobs")} records={records.data.jobs} />
        <AdminRecords title={t("errors")} records={records.data.errors} />
        <AdminRecords title={t("auditLogs")} records={records.data.auditLogs} />
      </div>
    </div>
  )
}

function AdminRecords({
  title,
  records,
}: {
  title: string
  records: Record<string, unknown>[]
}) {
  const { t } = useLanguage()
  return (
    <section className="overflow-hidden rounded-2xl border bg-card">
      <h2 className="border-b px-5 py-4 font-semibold">{title}</h2>
      {records.length === 0 ? (
        <p className="p-5 text-sm text-muted-foreground">{t("noRecords")}</p>
      ) : (
        <ul className="divide-y">
          {records.slice(0, 8).map((record, index) => (
            <li
              className="flex items-center justify-between gap-4 px-5 py-3 text-sm"
              key={String(record.id ?? index)}
            >
              <span className="truncate font-medium">
                {String(
                  record.name ??
                    record.task_name ??
                    record.action ??
                    record.error_type ??
                    record.id ??
                    "—",
                )}
              </span>
              <span className="shrink-0 text-muted-foreground">
                {String(record.status ?? record.plan_id ?? "")}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
