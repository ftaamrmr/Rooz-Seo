import { expect, test } from "./fixtures"

const accountId = "9be5dc21-4bb0-4843-8a47-1bf76a218a48"
const storeId = "e0209739-91d5-43a0-93d5-52c2b759cebc"
const auditId = "caee6c93-2755-4a24-9d02-cf5607227ab9"
const store = {
  id: storeId,
  account_id: accountId,
  name: "Test shop",
  domain: "shop.example.com",
  platform: "salla",
  crawl_approved_at: "2026-12-20T10:00:00Z",
  created_at: "2026-12-20T10:00:00Z",
}
const capability = {
  dispatch_enabled: false,
  can_request: false,
  domain_approved: true,
  is_owner: true,
  max_pages: 20,
  monthly_audits: 3,
}
const audit = {
  id: auditId,
  account_id: accountId,
  store_id: storeId,
  page_limit: 20,
  status: "completed",
  created_at: "2026-12-20T10:00:00Z",
  execution_requested_at: "2026-12-20T10:00:00Z",
}

test("Shows a disabled audit action and honest empty state", async ({
  page,
}) => {
  await page.route("**/api/v1/stores", (route) =>
    route.fulfill({ json: { data: [store], count: 1 } }),
  )
  await page.route("**/audit-capabilities", (route) =>
    route.fulfill({ json: capability }),
  )
  await page.route(/\/audit-reservations\?/, (route) =>
    route.fulfill({ json: [] }),
  )
  await page.goto("/audits")
  await expect(page.getByRole("heading", { name: "SEO Audits" })).toBeVisible()
  await expect(page.getByText("Product SEO", { exact: true })).toHaveCount(0)
  await expect(
    page.getByRole("heading", { name: "Salla product audit" }),
  ).toHaveCount(0)
  await expect(page.getByText("GEO", { exact: true })).toHaveCount(0)
  await expect(page.getByRole("button", { name: "Start audit" })).toBeDisabled()
  await expect(
    page.getByText(
      "Automated auditing is not enabled yet. Saved reports are available.",
    ),
  ).toBeVisible()
  await expect(
    page.getByText("No audits recorded for this store yet."),
  ).toBeVisible()
})

test("Displays persisted findings with actionable evidence", async ({
  page,
}) => {
  await page.route("**/api/v1/stores", (route) =>
    route.fulfill({ json: { data: [store], count: 1 } }),
  )
  await page.route("**/audit-capabilities", (route) =>
    route.fulfill({ json: capability }),
  )
  await page.route(/\/audit-reservations\?/, (route) =>
    route.fulfill({ json: [audit] }),
  )
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [
          {
            id: "page-1",
            url: "https://shop.example.com/",
            status_code: 200,
            title: "Test shop homepage",
            error_type: null,
          },
        ],
        findings: [
          {
            id: "finding-1",
            url: "https://shop.example.com/",
            code: "meta_description_missing",
            severity: "warning",
            evidence: "No description recorded",
            created_at: audit.created_at,
          },
        ],
      },
    }),
  )
  await page.goto("/audits")
  await expect(
    page.getByRole("heading", { name: "What should I fix?" }),
  ).toBeVisible()
  await expect(page.getByText("Start with this fix")).toBeVisible()
  await expect(page.getByText("Missing meta description")).toBeVisible()
  await expect(page.getByText("Test shop homepage")).toBeVisible()
  await page.getByText("Show evidence").click()
  await expect(page.getByText("No description recorded")).toBeVisible()
  await expect(page.getByRole("button", { name: "Start audit" })).toBeDisabled()
})

test("Explicitly submits an audit only when server capability allows it", async ({
  page,
}) => {
  let started = false
  await page.route("**/api/v1/stores", (route) =>
    route.fulfill({ json: { data: [store], count: 1 } }),
  )
  await page.route("**/audit-capabilities", (route) =>
    route.fulfill({
      json: { ...capability, dispatch_enabled: true, can_request: true },
    }),
  )
  const queued = { ...audit, status: "reserved" }
  await page.route(/\/audit-reservations(?:\?|$)/, async (route) => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({
        store_id: storeId,
        page_limit: 20,
      })
      started = true
      await route.fulfill({ status: 201, json: queued })
    } else {
      await route.fulfill({ json: started ? [queued] : [] })
    }
  })
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "reserved",
        pages: [],
        findings: [],
      },
    }),
  )
  await page.goto("/audits")
  await expect(page.getByRole("button", { name: "Start audit" })).toBeEnabled()
  await expect(page.getByLabel("Maximum requests")).not.toBeVisible()
  await page.getByText("Advanced audit options").click()
  await expect(page.getByLabel("Maximum requests")).toHaveValue("20")
  await page.getByText("Advanced audit options").click()
  expect(started).toBe(false)
  await page.getByRole("button", { name: "Start audit" }).click()
  await expect(page.getByText("Awaiting execution")).toBeVisible()
  await expect(
    page.getByText("No page results have been recorded yet."),
  ).toBeVisible()
})

test("A linked demo shows a single product-inspection action and real sample evidence", async ({
  page,
}) => {
  let inspected = false
  await page.route("**/api/v1/stores", (route) =>
    route.fulfill({ json: { data: [store], count: 1 } }),
  )
  await page.route("**/audit-capabilities", (route) =>
    route.fulfill({ json: capability }),
  )
  await page.route(/\/audit-reservations\?/, (route) =>
    route.fulfill({ json: [] }),
  )
  const empty = { last_attempt_at: null, last_success_at: null, evidence: null }
  const saved = {
    last_attempt_at: "2026-12-22T09:00:00Z",
    last_success_at: "2026-12-22T09:00:03Z",
    evidence: {
      scope: "first_page",
      inspected_products: 1,
      reported_total_products: 30,
      total_pages: 2,
      incomplete_product_ids: ["555"],
      product_names: [{ product_id: "555", name: "Premium oud" }],
      findings: [
        { product_id: "555", code: "missing_description", affected_count: 1 },
      ],
    },
  }
  const products = `**/salla/demo/accounts/${accountId}/stores/${storeId}/products`
  await page.route(products, (route) =>
    route.fulfill({ json: inspected ? saved : empty }),
  )
  await page.route(`${products}/sync`, async (route) => {
    expect(route.request().method()).toBe("POST")
    inspected = true
    await route.fulfill({ json: saved })
  })
  await page.goto("/audits")
  const panel = page.getByRole("region", { name: "Salla product audit" })
  await expect(panel).toBeVisible()
  await expect(panel.getByText("Demo — first page only")).toBeVisible()
  await expect(panel.getByText("No saved product audit yet.")).toBeVisible()
  expect(inspected).toBe(false)
  await panel.getByRole("button", { name: "Inspect products" }).click()
  await expect(
    panel.getByText("Inspected 1 of 30 products (reported by Salla)"),
  ).toBeVisible()
  await expect(panel.getByText("Premium oud")).toBeVisible()
  await expect(
    panel.getByText("Add a clear product description."),
  ).toBeVisible()
  await expect(panel.getByText("Incomplete product records: 1")).toBeVisible()
  // A subsequent authorization failure must hide the previously visible report.
  await page.unroute(products)
  await page.route(products, (route) =>
    route.fulfill({
      status: 409,
      json: { detail: "Salla connection unavailable" },
    }),
  )
  await page.reload()
  await expect(page.getByRole("heading", { name: "SEO Audits" })).toBeVisible()
  await expect(panel).toHaveCount(0)
})
