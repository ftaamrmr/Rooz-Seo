import { expect, test } from "@playwright/test"
import {
  BenchmarkImportError,
  benchmarkComparison,
  MAX_LIGHTHOUSE_FILE_BYTES,
  parseBenchmarkReport,
} from "../src/lib/competitor-benchmark"
import { lighthouseFixture } from "./benchmark-fixtures"

const domain = "shop.example.com"
const other = "competitor.example.com"

test("Lighthouse benchmark compares explicit measurements and binary audit gaps", () => {
  const store = parseBenchmarkReport(
    JSON.stringify(lighthouseFixture(domain)),
    domain,
    "store",
  )
  const competitor = parseBenchmarkReport(
    JSON.stringify(lighthouseFixture(other, true)),
    domain,
    "competitor",
  )
  const comparison = benchmarkComparison(store, competitor)
  expect(comparison.comparable).toBe(true)
  expect(comparison.metrics).toContainEqual({
    key: "largest-contentful-paint",
    own: 3200,
    other: 1800,
  })
  expect(comparison.metrics).toContainEqual({ key: "seo", own: 80, other: 100 })
  expect(comparison.opportunities).toEqual([
    { key: "meta-description", observedGap: true },
  ])
  expect(store.reviews["link-text"]).toBeUndefined()
})

test("Lighthouse benchmark does not treat unmatched test settings or missing metrics as equal", () => {
  const own = lighthouseFixture(domain)
  const rival = lighthouseFixture(other, true)
  const store = parseBenchmarkReport(JSON.stringify(own), domain, "store")
  const competitor = parseBenchmarkReport(
    JSON.stringify({
      ...rival,
      configSettings: {
        ...rival.configSettings,
        throttling: { ...rival.configSettings.throttling, rttMs: 250 },
      },
      audits: {},
      categories: { seo: { score: 1 } },
    }),
    domain,
    "competitor",
  )
  const result = benchmarkComparison(store, competitor)
  expect(result.comparable).toBe(false)
  expect(result.metrics).toContainEqual({
    key: "largest-contentful-paint",
    own: 3200,
    other: undefined,
  })
  expect(result.opportunities).toEqual([
    { key: "meta-description", observedGap: false },
  ])
  const wrapped = parseBenchmarkReport(
    JSON.stringify({ lighthouseResult: rival }),
    domain,
    "competitor",
  )
  expect(wrapped.source).toBe("pagespeed")
  expect(benchmarkComparison(store, wrapped).comparable).toBe(false)
})

test("Lighthouse import rejects malformed, non-public, wrong-store and failed reports", () => {
  const base = lighthouseFixture(domain)
  for (const input of [
    "",
    "x".repeat(MAX_LIGHTHOUSE_FILE_BYTES + 1),
    "{invalid",
    JSON.stringify({ ...base, runtimeError: { code: "failed" } }),
    JSON.stringify({ ...base, requestedUrl: "http://127.0.0.1/product" }),
    JSON.stringify({
      ...base,
      requestedUrl: `https://${domain}/product?token=private`,
    }),
    JSON.stringify({ ...base, finalDisplayedUrl: `https://${other}/product` }),
    JSON.stringify({
      ...base,
      configSettings: { ...base.configSettings, gatherMode: "timespan" },
    }),
    JSON.stringify({
      ...base,
      categories: { performance: { score: 2 } },
      audits: {},
    }),
  ]) {
    expect(() => parseBenchmarkReport(input, domain, "store")).toThrow(
      BenchmarkImportError,
    )
  }
  expect(() =>
    parseBenchmarkReport(JSON.stringify(base), domain, "competitor"),
  ).toThrow(BenchmarkImportError)
  expect(() =>
    parseBenchmarkReport(
      JSON.stringify(lighthouseFixture(other)),
      domain,
      "store",
    ),
  ).toThrow(BenchmarkImportError)
})

test("Lighthouse import retains only whitelisted scalars and suppresses noisy runs", () => {
  const own = lighthouseFixture(domain)
  const store = parseBenchmarkReport(
    JSON.stringify({
      ...own,
      rawPrivateField: "do-not-retain",
      runWarnings: ["do-not-retain"],
    }),
    domain,
    "store",
  )
  expect(JSON.stringify(store)).not.toContain("do-not-retain")
  const rival = parseBenchmarkReport(
    JSON.stringify(lighthouseFixture(other, true)),
    domain,
    "competitor",
  )
  expect(benchmarkComparison(store, rival).comparable).toBe(false)
  expect(benchmarkComparison(store, rival).opportunities[0].observedGap).toBe(
    false,
  )
})
