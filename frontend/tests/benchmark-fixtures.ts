// Synthetic, public-page-only report fixture. No live site or provider call.
export function lighthouseFixture(host: string, competitor = false) {
  return {
    lighthouseVersion: "13.0.0",
    requestedUrl: `https://${host}/product`,
    finalDisplayedUrl: `https://${host}/product`,
    fetchTime: "2026-12-22T09:00:00.000Z",
    runWarnings: [],
    configSettings: {
      gatherMode: "navigation",
      formFactor: "mobile",
      throttlingMethod: "simulate",
      throttling: {
        rttMs: 150,
        throughputKbps: 1600,
        cpuSlowdownMultiplier: 4,
      },
      screenEmulation: {
        mobile: true,
        width: 360,
        height: 640,
        deviceScaleFactor: 2,
        disabled: false,
      },
    },
    categories: {
      performance: { score: competitor ? 0.9 : 0.6 },
      seo: { score: competitor ? 1 : 0.8 },
    },
    audits: {
      "largest-contentful-paint": {
        scoreDisplayMode: "numeric",
        numericUnit: "millisecond",
        numericValue: competitor ? 1800 : 3200,
      },
      "cumulative-layout-shift": {
        scoreDisplayMode: "numeric",
        numericUnit: "unitless",
        numericValue: competitor ? 0.02 : 0.18,
      },
      "meta-description": {
        scoreDisplayMode: "binary",
        score: competitor ? 1 : 0,
      },
      "document-title": { scoreDisplayMode: "binary", score: 1 },
      "link-text": { scoreDisplayMode: "notApplicable", score: null },
    },
  }
}
