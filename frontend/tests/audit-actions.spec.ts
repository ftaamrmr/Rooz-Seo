import { readFile } from "node:fs/promises"
import { lighthouseFixture } from "./benchmark-fixtures"
import { expect, type Page, test } from "./fixtures"

const accountId = "9be5dc21-4bb0-4843-8a47-1bf76a218a48"
const storeId = "e0209739-91d5-43a0-93d5-52c2b759cebc"
const auditId = "caee6c93-2755-4a24-9d02-cf5607227ab9"
const oldId = "47851950-55e4-43a6-89de-118f338f7e1c"
const date = "2026-12-22T09:00:00Z"
const oldDate = "2026-12-20T09:00:00Z"
const base = "https://shop.example.com"
const audit = {
  id: auditId,
  account_id: accountId,
  store_id: storeId,
  page_limit: 20,
  status: "completed",
  created_at: date,
}
const old = { ...audit, id: oldId, created_at: oldDate }
const store = {
  id: storeId,
  account_id: accountId,
  name: "Test shop",
  domain: "shop.example.com",
  platform: "salla",
  crawl_approved_at: oldDate,
  created_at: oldDate,
}

async function mockAudit(page: Page, history: object[] = [audit]) {
  await page.route("**/api/v1/stores", (route) =>
    route.fulfill({ json: { data: [store], count: 1 } }),
  )
  await page.route("**/audit-capabilities", (route) =>
    route.fulfill({
      json: {
        dispatch_enabled: false,
        can_request: false,
        domain_approved: true,
        is_owner: true,
        max_pages: 20,
        monthly_audits: 3,
      },
    }),
  )
  await page.route(/\/audit-reservations\?/, (route) =>
    route.fulfill({ json: history }),
  )
}

function htmlPage(id: string, path: string, status = 200) {
  return {
    id,
    url: `${base}${path}`,
    status_code: status,
    content_type: "text/html; charset=utf-8",
    response_bytes: 256,
    title: id,
    error_type: status === 200 ? null : "fetch_failed",
  }
}
function finding(
  id: string,
  path: string,
  code: string,
  severity = "warning",
  evidence = "Recorded evidence",
) {
  return {
    id,
    url: `${base}${path}`,
    code,
    severity,
    evidence,
    created_at: date,
  }
}

test("Compares only successful shared HTML pages and identifies observed differences", async ({
  page,
}) => {
  await mockAudit(page, [audit, old])
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [
          htmlPage("new-shared", "/shared"),
          htmlPage("new-only", "/new"),
          htmlPage("failed", "/failed", 503),
        ],
        findings: [
          finding("new-1", "/shared", "h1_missing"),
          finding("new-2", "/shared", "canonical_missing"),
          finding("new-3", "/new", "title_missing"),
        ],
      },
    }),
  )
  await page.route(`**/audit-reservations/${oldId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: oldId,
        status: "completed",
        pages: [
          htmlPage("old-shared", "/shared"),
          htmlPage("old-only", "/old"),
          htmlPage("old-success", "/failed"),
        ],
        findings: [
          finding("old-1", "/shared", "meta_description_missing"),
          finding("old-2", "/shared", "canonical_missing"),
          finding("old-3", "/old", "title_missing"),
          finding("old-4", "/failed", "title_missing"),
        ],
      },
    }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", {
    name: "What changed since the previous audit?",
  })
  await expect(panel.getByText("Shared pages: 1")).toBeVisible()
  await expect(
    panel
      .getByText("Persistent findings", { exact: true })
      .locator("..")
      .getByText("1", { exact: true }),
  ).toBeVisible()
  await panel.getByText("View changed findings").click()
  await expect(panel.getByText("Findings no longer observed (1)")).toBeVisible()
  await expect(panel.getByText("Newly observed findings (1)")).toBeVisible()
  await expect(panel.getByText("Missing meta description")).toBeVisible()
  await expect(panel.getByText("Missing H1")).toBeVisible()
  await expect(panel.getByText(`${base}/old`, { exact: true })).toHaveCount(0)
  await expect(panel.getByText(`${base}/new`, { exact: true })).toHaveCount(0)
  await expect(panel.getByText(`${base}/failed`, { exact: true })).toHaveCount(
    0,
  )
})

test("Comparison does not report improvement when previous data is denied", async ({
  page,
}) => {
  await mockAudit(page, [audit, old])
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [htmlPage("current", "/")],
        findings: [],
      },
    }),
  )
  await page.route(`**/audit-reservations/${oldId}/results`, (route) =>
    route.fulfill({ status: 403, json: { detail: "Forbidden" } }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", {
    name: "What changed since the previous audit?",
  })
  await expect(panel.getByRole("alert")).toBeVisible()
  await expect(
    panel.getByText("Findings no longer observed", { exact: true }),
  ).toHaveCount(0)
})

test("Priority filters and CSV use recorded evidence and protect spreadsheet cells", async ({
  page,
}) => {
  await mockAudit(page)
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [htmlPage("home", "/")],
        findings: [
          finding(
            "priority",
            "/",
            "meta_description_missing",
            "warning",
            "=1+1",
          ),
          finding(
            "other",
            "/",
            "canonical_missing",
            "info",
            'Evidence, with "quotes"',
          ),
        ],
      },
    }),
  )
  await page.goto("/audits")
  await page.getByRole("button", { name: /Priority only/ }).click()
  await expect(
    page.getByText("Missing meta description", { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText("Missing canonical", { exact: true }),
  ).toHaveCount(0)
  await page.getByRole("button", { name: /Other reviews/ }).click()
  await expect(
    page.getByText("Missing canonical", { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText("Missing meta description", { exact: true }),
  ).toHaveCount(0)
  const downloadPromise = page.waitForEvent("download")
  await page.getByRole("button", { name: "Download repair plan CSV" }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe("rooz-seo-repair-plan.csv")
  const filename = await download.path()
  expect(filename).toBeTruthy()
  const csv = await readFile(filename!, "utf8")
  expect(csv).toContain('"Completed audit"')
  expect(csv).toContain('"Missing meta description"')
  expect(csv).toContain('"Missing canonical"')
  expect(csv).toContain('"\'=1+1"')
  expect(csv).toContain('"Evidence, with ""quotes"""')
  expect(csv).not.toContain('"=1+1"')
})

test("Product plan groups multiple findings and exports first-page scope", async ({
  page,
}) => {
  await mockAudit(page, [])
  await page.route(
    `**/salla/demo/accounts/${accountId}/stores/${storeId}/products`,
    (route) =>
      route.fulfill({
        json: {
          last_attempt_at: date,
          last_success_at: date,
          evidence: {
            scope: "first_page",
            inspected_products: 2,
            reported_total_products: 30,
            incomplete_product_ids: ["567"],
            product_names: [
              { product_id: "555", name: "=1+1" },
              { product_id: "567", name: "Incomplete product" },
            ],
            findings: [
              {
                product_id: "555",
                code: "missing_description",
                affected_count: 1,
              },
              {
                product_id: "555",
                code: "missing_image_alt",
                affected_count: 3,
              },
            ],
          },
        },
      }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", { name: "Salla product audit" })
  await expect(
    panel
      .getByText("Products to review", { exact: true })
      .locator("..")
      .getByText("1", { exact: true }),
  ).toBeVisible()
  await expect(panel.getByText("=1+1", { exact: true })).toHaveCount(1)
  await expect(
    panel.getByText("Add a clear product description."),
  ).toBeVisible()
  await expect(
    panel.getByText("Add descriptive alternative text to product images."),
  ).toBeVisible()
  const pending = page.waitForEvent("download")
  await panel
    .getByRole("button", { name: "Download product repair plan CSV" })
    .click()
  const download = await pending
  const filename = await download.path()
  const csv = await readFile(filename!, "utf8")
  expect(csv).toContain('"First-page sample only"')
  expect(csv).toContain('"\'=1+1"')
  expect(csv).toContain('"567"')
  expect(csv).toContain('"Incomplete data"')
  expect(csv).not.toContain('"=1+1"')
})

test("Comparison does not infer a fix from an empty or non-overlapping page", async ({
  page,
}) => {
  await mockAudit(page, [audit, old])
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [
          { ...htmlPage("empty", "/shared"), response_bytes: 0 },
          htmlPage("new", "/new"),
        ],
        findings: [],
      },
    }),
  )
  await page.route(`**/audit-reservations/${oldId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: oldId,
        status: "completed",
        pages: [htmlPage("old", "/shared")],
        findings: [finding("old-finding", "/shared", "title_missing")],
      },
    }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", {
    name: "What changed since the previous audit?",
  })
  await expect(
    panel.getByText(
      "No nonempty HTML pages with HTTP 200 overlap between these audits.",
    ),
  ).toBeVisible()
  await expect(
    panel.getByText("Findings no longer observed", { exact: true }),
  ).toHaveCount(0)
})

test("Expanded product inspection reports page coverage and exports sample findings", async ({
  page,
}) => {
  await mockAudit(page, [])
  await page.route(
    `**/salla/demo/accounts/${accountId}/stores/${storeId}/products`,
    (route) =>
      route.fulfill({
        json: {
          page_limit: 3,
          last_attempt_at: date,
          last_success_at: date,
          evidence: {
            scope: "bounded_pages",
            inspected_pages: 3,
            total_pages: 4,
            all_reported_pages_read: false,
            inspected_products: 60,
            reported_total_products: 75,
            incomplete_product_ids: [],
            product_names: [{ product_id: "555", name: "Oud" }],
            findings: [
              {
                product_id: "555",
                code: "duplicate_seo_title_in_sample",
                affected_count: 2,
              },
            ],
          },
        },
      }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", { name: "Salla product audit" })
  await expect(panel.getByText("Demo — up to 60 products")).toBeVisible()
  await expect(
    panel.getByText("Multi-page sample · Pages read: 3 / 4"),
  ).toBeVisible()
  await expect(
    panel.getByText(
      "Distinguish the SEO title from other products in this sample.",
    ),
  ).toBeVisible()
  await expect(
    panel.getByText("All pages reported by Salla were read in this inspection"),
  ).toHaveCount(0)
  const pending = page.waitForEvent("download")
  await panel
    .getByRole("button", { name: "Download product repair plan CSV" })
    .click()
  const download = await pending
  const csv = await readFile((await download.path())!, "utf8")
  expect(csv).toContain('"Multi-page sample"')
  expect(csv).toContain('"Pages read","Reported total pages"')
  expect(csv).toContain('"60","75","3","4"')
  expect(csv).toContain('"Duplicate SEO title in sample"')
  expect(csv).not.toContain('"First-page sample only"')
})

test("Daily action plan selects three distinct pages and tracks review, not fixes", async ({
  page,
}) => {
  await mockAudit(page, [audit, old])
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [
          htmlPage("critical", "/urgent"),
          htmlPage("warning-a", "/title"),
          htmlPage("warning-b", "/description"),
          htmlPage("info", "/lowest"),
        ],
        findings: [
          finding("lowest", "/lowest", "title_short", "info"),
          finding("first", "/urgent", "http_error", "critical"),
          finding("duplicate", "/urgent", "http_error", "critical"),
          finding("other", "/urgent", "title_missing", "warning"),
          finding("second", "/title", "json_ld_invalid", "warning"),
          finding(
            "third",
            "/description",
            "meta_description_missing",
            "warning",
          ),
        ],
      },
    }),
  )
  await page.route(`**/audit-reservations/${oldId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: oldId,
        status: "completed",
        pages: [htmlPage("older", "/urgent")],
        findings: [finding("old-urgent", "/urgent", "http_error", "critical")],
      },
    }),
  )
  await page.goto("/audits")
  const plan = page.getByRole("region", { name: "Daily action plan" })
  await expect(plan.getByText("Tasks reviewed: 0 / 3")).toBeVisible()
  await plan.getByRole("button", { name: "Start action plan" }).click()
  const tasks = plan.getByRole("checkbox")
  await expect(tasks).toHaveCount(3)
  await expect(tasks.first()).toHaveAccessibleName(/urgent/)
  await expect(plan.getByText("HTTP error", { exact: true })).toHaveCount(1)
  await expect(plan.getByText("Invalid JSON-LD syntax")).toBeVisible()
  await expect(plan.getByText(`${base}/lowest`, { exact: true })).toHaveCount(0)
  await tasks.first().check()
  await expect(plan.getByText("Tasks reviewed: 1 / 3")).toBeVisible()
  await expect(plan.getByText(/not proof of a fix/)).toBeVisible()
  await tasks.nth(1).check()
  await tasks.nth(2).check()
  await expect(plan.getByText(/You reviewed this plan/)).toBeVisible()
  await tasks.first().uncheck()
  await expect(plan.getByText("Tasks reviewed: 2 / 3")).toBeVisible()

  // Selecting a different report resets temporary review marks, even when
  // the same page URL has a finding in both reports.
  await page
    .getByRole("button", { name: /Completed/ })
    .last()
    .click()
  await expect(plan.getByText("Tasks reviewed: 0 / 1")).toBeVisible()
})

test("Partial technical audit does not offer a daily plan", async ({
  page,
}) => {
  await mockAudit(page, [{ ...audit, status: "failed" }])
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "failed",
        pages: [htmlPage("partial", "/")],
        findings: [finding("partial", "/", "title_missing")],
      },
    }),
  )
  await page.goto("/audits")
  await expect(
    page.getByText("Missing page title", { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByRole("region", { name: "Daily action plan" }),
  ).toHaveCount(0)
})

test("Product action plan uses recorded findings and labels incomplete records", async ({
  page,
}) => {
  await mockAudit(page, [])
  await page.route(
    `**/salla/demo/accounts/${accountId}/stores/${storeId}/products`,
    (route) =>
      route.fulfill({
        json: {
          last_attempt_at: date,
          last_success_at: date,
          evidence: {
            scope: "bounded_pages",
            inspected_products: 4,
            reported_total_products: 4,
            incomplete_product_ids: ["9"],
            product_names: [
              { product_id: "1", name: "Oud" },
              { product_id: "2", name: "Bakhoor" },
              { product_id: "9", name: "Incomplete" },
            ],
            findings: [
              {
                product_id: "2",
                code: "missing_image_alt",
                affected_count: 1,
              },
              {
                product_id: "1",
                code: "missing_seo_title",
                affected_count: 1,
              },
            ],
          },
        },
      }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", { name: "Salla product audit" })
  const plan = panel.getByRole("region", { name: "Daily action plan" })
  await expect(plan.getByText("From the saved product sample")).toBeVisible()
  await plan.getByRole("button", { name: "Start action plan" }).click()
  await expect(plan.getByRole("checkbox")).toHaveCount(3)
  await expect(plan.getByRole("checkbox").first()).toHaveAccessibleName(/Oud/)
  await expect(plan.getByText("Incomplete data", { exact: true })).toBeVisible()
  await expect(
    plan.getByText("Review the product data in Salla before making changes."),
  ).toBeVisible()
  await plan.getByRole("checkbox").first().check()
  await expect(plan.getByText("Tasks reviewed: 1 / 3")).toBeVisible()
})

test("AI copy is opt-in, product-scoped and editable without publishing", async ({
  page,
}) => {
  await mockAudit(page, [])
  const endpoint = `**/salla/demo/accounts/${accountId}/stores/${storeId}/products`
  await page.route(endpoint, (route) =>
    route.fulfill({
      json: {
        ai_draft_enabled: true,
        last_attempt_at: date,
        last_success_at: date,
        evidence: {
          scope: "first_page",
          inspected_products: 1,
          reported_total_products: 1,
          incomplete_product_ids: [],
          findings: [],
          product_names: [{ product_id: "555", name: "Oud" }],
        },
      },
    }),
  )
  let count = 0
  await page.route(`${endpoint}/ai-draft`, async (route) => {
    count += 1
    expect(route.request().postDataJSON()).toEqual({
      product_id: "555",
      facts: "6 ml",
      language: "en",
      consent: true,
    })
    await route.fulfill({
      json: {
        title: "Oud",
        meta_description: "6 ml",
        description: "Oud in a 6 ml package.",
      },
    })
  })
  await page.goto("/audits")
  const panel = page.getByRole("region", { name: "Product copy assistant" })
  await expect(panel).toBeVisible()
  await panel.getByLabel("Choose product").selectOption("555")
  await panel.getByLabel("Confirmed product facts").fill("6 ml")
  await panel.getByLabel("Draft language").selectOption("en")
  const generate = panel.getByRole("button", { name: "Generate draft" })
  await expect(generate).toBeDisabled()
  expect(count).toBe(0)
  await panel.getByRole("checkbox").check()
  await generate.click()
  await expect.poll(() => count).toBe(1)
  await expect(panel.getByText(/AI drafts can contain errors/)).toBeVisible()
  const title = panel.getByRole("textbox", { name: "SEO title", exact: true })
  await expect(title).toHaveValue("Oud")
  await title.fill("Reviewed oud")
  await expect(title).toHaveValue("Reviewed oud")
  expect(count).toBe(1)
})

test("Search opportunities use a local confirmed Queries CSV and clear when removed", async ({
  page,
}) => {
  await mockAudit(page, [])
  await page.route("**/salla/demo/**/products", (route) =>
    route.fulfill({ status: 404, json: { detail: "Not found" } }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", {
    name: "Google search opportunities",
  })
  await expect(panel).toBeVisible()
  const input = panel.getByLabel("Choose Queries CSV")
  await expect(input).toBeDisabled()
  await panel.getByRole("checkbox").check()
  await input.setInputFiles({
    name: "Queries.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Top queries,Clicks,Impressions,CTR,Position\noud,1,100,1%,6\noud oil,2,80,2.5%,25\n=1+1,0,60,0%,10",
    ),
  })
  await expect(panel.getByText("Imported report analyzed")).toBeVisible()
  await expect(panel.getByText("oud", { exact: true })).toBeVisible()
  await panel.getByLabel("Opportunity type").selectOption("snippet")
  await expect(panel.getByText("oud oil", { exact: true })).toHaveCount(0)
  const downloadPromise = page.waitForEvent("download")
  await panel
    .getByRole("button", { name: "Download search opportunities" })
    .click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe("rooz-seo-search-opportunities.csv")
  const filename = await download.path()
  expect(filename).toBeTruthy()
  const csv = await readFile(filename!, "utf8")
  expect(csv).toContain('"oud"')
  expect(csv).toContain('"\'=1+1"')
  expect(csv).not.toContain('"oud oil"')
  await panel.getByRole("button", { name: "Remove report" }).click()
  await expect(panel.getByText("Imported report analyzed")).toHaveCount(0)
  await expect(input).toBeDisabled()
})

test("Search opportunities reject wrong CSV and clear old data on failed replacement", async ({
  page,
}) => {
  await mockAudit(page, [])
  await page.route("**/salla/demo/**/products", (route) =>
    route.fulfill({ status: 404, json: { detail: "Not found" } }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", {
    name: "Google search opportunities",
  })
  await panel.getByRole("checkbox").check()
  const input = panel.getByLabel("Choose Queries CSV")
  await input.setInputFiles({
    name: "Queries.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Top queries,Clicks,Impressions,CTR,Position\noud,1,100,1%,6",
    ),
  })
  await expect(panel.getByText("Imported report analyzed")).toBeVisible()
  await input.setInputFiles({
    name: "Pages.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Top pages,Clicks,Impressions,CTR,Position\n/oud,1,100,1%,6",
    ),
  })
  await expect(panel.getByRole("alert")).toBeVisible()
  await expect(panel.getByText("Imported report analyzed")).toHaveCount(0)
  await expect(panel.getByText("oud", { exact: true })).toHaveCount(0)
})

test("GEO readiness shows only recorded notes from successful HTML pages", async ({
  page,
}) => {
  await mockAudit(page)
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [
          htmlPage("home", "/"),
          htmlPage("product", "/product"),
          htmlPage("failed", "/failed", 503),
        ],
        findings: [
          finding("snippet", "/", "geo_snippet_blocked", "info"),
          finding(
            "product",
            "/product",
            "geo_product_description_review",
            "info",
          ),
          finding("ignored", "/failed", "geo_googlebot_noindex", "info"),
          finding("general", "/", "title_long", "warning"),
        ],
      },
    }),
  )
  await page.goto("/audits")
  const geo = page.getByRole("region", {
    name: "Answer engine readiness (GEO)",
  })
  await expect(geo).toBeVisible()
  await expect(geo.getByText("Indexing and snippet controls")).toBeVisible()
  await expect(geo.getByText("Structured data", { exact: true })).toBeVisible()
  await expect(
    geo.getByText(/does not test visibility in ChatGPT/),
  ).toBeVisible()
  await geo.getByRole("button", { name: "View notes and repair steps" }).click()
  await expect(page.getByRole("button", { name: /GEO notes/ })).toHaveAttribute(
    "aria-pressed",
    "true",
  )
  await expect(
    page.getByRole("heading", { name: "Text snippet restricted", exact: true }),
  ).toBeVisible()
  await expect(
    page.getByRole("heading", {
      name: "Review product description in structured data",
      exact: true,
    }),
  ).toBeVisible()
  await expect(
    page.getByRole("heading", {
      name: "Googlebot-specific noindex",
      exact: true,
    }),
  ).toHaveCount(0)
  await expect(
    page.getByRole("heading", { name: "Long title", exact: true }),
  ).toHaveCount(0)
})

test("GEO readiness does not imply positive results from old or empty evidence", async ({
  page,
}) => {
  await mockAudit(page)
  await page.route(`**/audit-reservations/${auditId}/results`, (route) =>
    route.fulfill({
      json: {
        reservation_id: auditId,
        status: "completed",
        pages: [htmlPage("home", "/")],
        findings: [],
      },
    }),
  )
  await page.goto("/audits")
  const geo = page.getByRole("region", {
    name: "Answer engine readiness (GEO)",
  })
  await expect(geo.getByText(/This does not establish readiness/)).toBeVisible()
  await expect(geo.getByText(/Older reports may not include/)).toBeVisible()
  await expect(
    geo.getByRole("button", { name: "View notes and repair steps" }),
  ).toHaveCount(0)
})

test("Competitor benchmark imports local reports, compares measurements and removes stale data", async ({
  page,
}) => {
  await mockAudit(page, [])
  await page.route("**/salla/demo/**/products", (route) =>
    route.fulfill({ status: 404, json: { detail: "Not found" } }),
  )
  await page.goto("/audits")
  const panel = page.getByRole("region", { name: "Competitor page benchmark" })
  const storeReport = panel.getByLabel("Your store report")
  const competitorReport = panel.getByLabel("Competitor report")
  await expect(storeReport).toBeDisabled()
  await panel.getByRole("checkbox").check()
  await storeReport.setInputFiles({
    name: "store.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(lighthouseFixture(store.domain))),
  })
  await expect(panel.getByText("Report read", { exact: true })).toHaveCount(1)
  await competitorReport.setInputFiles({
    name: "competitor.json",
    mimeType: "application/json",
    buffer: Buffer.from(
      JSON.stringify(lighthouseFixture("competitor.example.com", true)),
    ),
  })
  await expect(panel.getByText("Comparison results")).toBeVisible()
  await expect(panel.getByText(/Recorded test settings match/)).toBeVisible()
  await expect(
    panel.getByText("Competitor passed this check in its imported report"),
  ).toBeVisible()
  const downloadPromise = page.waitForEvent("download")
  await panel.getByRole("button", { name: "Download benchmark plan" }).click()
  const download = await downloadPromise
  expect(download.suggestedFilename()).toBe("rooz-seo-competitor-benchmark.csv")
  const filename = await download.path()
  expect(filename).toBeTruthy()
  expect(await readFile(filename!, "utf8")).toContain(
    "Largest Contentful Paint (LCP)",
  )
  await competitorReport.setInputFiles({
    name: "bad.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify(lighthouseFixture(store.domain))),
  })
  await expect(panel.getByRole("alert")).toBeVisible()
  await expect(panel.getByText("Comparison results")).toHaveCount(0)
  await panel.getByRole("button", { name: "Remove both reports" }).click()
  await expect(storeReport).toBeDisabled()
})
