import { expect, type Page, test } from "./fixtures"

const accountId = "9be5dc21-4bb0-4843-8a47-1bf76a218a48"
const storeId = "e0209739-91d5-43a0-93d5-52c2b759cebc"
const auditId = "caee6c93-2755-4a24-9d02-cf5607227ab9"
const createdAt = "2026-12-20T10:00:00Z"
const account = {
  id: accountId,
  name: "Test account",
  plan_id: "free-plan",
  role: "owner",
  created_at: createdAt,
}
const store = {
  id: storeId,
  account_id: accountId,
  name: "Test shop",
  domain: "shop.example.com",
  platform: "salla",
  crawl_approved_at: createdAt,
  created_at: createdAt,
}
const audit = {
  id: auditId,
  account_id: accountId,
  store_id: storeId,
  status: "completed",
  page_limit: 20,
  created_at: createdAt,
}

async function mockStores(page: Page) {
  await page.route("**/api/v1/accounts", (route) =>
    route.fulfill({ json: { data: [account], count: 1 } }),
  )
  await page.route("**/api/v1/stores", (route) =>
    route.fulfill({
      json: {
        data: [
          store,
          {
            ...store,
            id: "85b2c361-43ff-417f-b74a-88c5442fd078",
            name: "Pending shop",
            domain: "pending.example.com",
            crawl_approved_at: null,
          },
        ],
        count: 2,
      },
    }),
  )
}

test("Dashboard shows actual store readiness and latest audit evidence", async ({
  page,
}) => {
  await mockStores(page)
  await page.route(/\/audit-reservations\?/, (route) => {
    const url = new URL(route.request().url())
    expect(url.pathname).toContain(accountId)
    expect(url.searchParams.get("store_id")).toBe(storeId)
    expect(url.searchParams.get("limit")).toBe("1")
    return route.fulfill({ json: [audit] })
  })
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [
          {
            id: "page-1",
            url: "https://shop.example.com/",
            title: "Test shop",
            status_code: 200,
            error_type: null,
          },
        ],
        findings: [
          {
            id: "finding-1",
            severity: "warning",
            code: "meta_description_missing",
            url: "https://shop.example.com/",
            evidence: "Missing description",
            created_at: createdAt,
          },
          {
            id: "finding-2",
            severity: "info",
            code: "canonical_missing",
            url: "https://shop.example.com/",
            evidence: "Missing canonical",
            created_at: createdAt,
          },
        ],
      },
    }),
  )
  await page.goto("/")
  await expect(
    page.getByText("Approved domains", { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText("Awaiting approval", { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText("Domain approval pending", { exact: true }),
  ).toBeVisible()
  const recap = page.getByRole("region", { name: "Latest audit" })
  await expect(recap.getByText("Store report: Test shop")).toBeVisible()
  await expect(recap.getByText("Completed", { exact: true })).toBeVisible()
  await expect(recap.getByText("1", { exact: true })).toHaveCount(2)
  await expect(
    recap.getByRole("link", { name: "View audit report" }),
  ).toHaveAttribute("href", `/audits?store=${storeId}`)
})

test("Dashboard does not invent audit metrics when no report exists", async ({
  page,
}) => {
  await mockStores(page)
  await page.route(/\/audit-reservations\?/, (route) =>
    route.fulfill({ json: [] }),
  )
  await page.goto("/")
  const recap = page.getByRole("region", { name: "Latest audit" })
  await expect(
    recap.getByText("No audit has been recorded for this store yet."),
  ).toBeVisible()
  await expect(recap.getByRole("link", { name: "SEO Audits" })).toBeVisible()
  await expect(recap.getByText("0", { exact: true })).toHaveCount(0)
})

test("Dashboard hides counts when access to the audit report is rejected", async ({
  page,
}) => {
  await mockStores(page)
  await page.route(/\/audit-reservations\?/, (route) =>
    route.fulfill({ json: [audit] }),
  )
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({ status: 403, json: { detail: "Forbidden" } }),
  )
  await page.goto("/")
  const recap = page.getByRole("region", { name: "Latest audit" })
  await expect(recap.getByRole("alert")).toBeVisible()
  await expect(recap.getByText("Recorded pages", { exact: true })).toHaveCount(
    0,
  )
  await expect(
    recap.getByText("Priority findings", { exact: true }),
  ).toHaveCount(0)
})
