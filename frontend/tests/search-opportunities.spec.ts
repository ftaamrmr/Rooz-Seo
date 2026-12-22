import { expect, test } from "@playwright/test"
import {
  findSearchOpportunities,
  MAX_QUERY_FILE_BYTES,
  parseSearchQueries,
  QueryImportError,
  summarizeQueries,
} from "../src/lib/search-opportunities"

const header = "Top queries,Clicks,Impressions,CTR,Position"

test("Queries import reads quoted English and Arabic fields and computes real ratios", () => {
  const queries = parseSearchQueries(
    `\uFEFF${header}\r\n"oud, perfume",1,100,1%,6.2\r\n"عود ""فاخر""",3,100,3%,12\r\noud oil,2,80,2.5%,25\r\nlow,1,10,10%,4\r\nunknown,0,38,0%,0\r\n`,
  )
  expect(queries[0].query).toBe("oud, perfume")
  expect(queries[1].query).toBe('عود "فاخر"')
  expect(findSearchOpportunities(queries).map((query) => query.kind)).toEqual([
    "snippet",
    "near_top",
    "content",
  ])
  expect(summarizeQueries(queries)).toEqual({
    clicks: 7,
    impressions: 328,
    ctr: (7 / 328) * 100,
  })
  const arabic = parseSearchQueries(
    "أهم طلبات البحث;النقرات;مرات الظهور;نسبة النقر إلى الظهور;متوسط الموضع\nعود;١;١٠٠;١٪;٥٫٢",
  )
  expect(arabic).toEqual([
    { query: "عود", clicks: 1, impressions: 100, ctr: 1, position: 5.2 },
  ])
})

test("Queries import rejects wrong report types and inconsistent or duplicate data", () => {
  for (const malformed of [
    "Top pages,Clicks,Impressions,CTR,Position\n/oud,1,50,2%,5",
    `${header}\noud,51,50,102%,5`,
    `${header}\noud,1,50,80%,5`,
    `${header}\noud,1,50,2%,5\nOUD,2,40,5%,5`,
    `${header}\n"oud,1,50,2%,5`,
    `${header}\noud,1,50,2%,0.1`,
    `${header}\noud,1,50,2%,5,extra`,
    `${header}\n${Array.from({ length: 1001 }, (_, i) => `q${i},1,50,2%,5`).join("\n")}`,
    "x".repeat(MAX_QUERY_FILE_BYTES + 1),
  ]) {
    expect(() => parseSearchQueries(malformed)).toThrow(QueryImportError)
  }
})

test("Queries import preserves only observed rows without extrapolating totals", () => {
  const queries = parseSearchQueries(
    `${header}\nknown,500,"1,000",50%,2\nzero,0,0,0%,0\n=1+1,0,50,0%,10`,
  )
  expect(summarizeQueries(queries).impressions).toBe(1050)
  expect(findSearchOpportunities(queries)).toEqual([
    {
      query: "=1+1",
      clicks: 0,
      impressions: 50,
      ctr: 0,
      position: 10,
      kind: "snippet",
    },
  ])
})
