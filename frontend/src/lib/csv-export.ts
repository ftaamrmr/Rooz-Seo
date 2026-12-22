// Keep merchant-controlled text literal when the CSV is opened in spreadsheets.
export function csvCell(value: string | number): string {
  const text = String(value)
  const safe =
    /^[=+@＝＋－＠-]/u.test(text.trimStart()) ||
    (text.length > 0 &&
      (text.charCodeAt(0) <= 32 || text.charCodeAt(0) === 127))
      ? `'${text}`
      : text
  return `"${safe.replace(/"/g, '""')}"`
}

export function downloadCsv(filename: string, rows: (string | number)[][]) {
  const csv = `\uFEFF${rows.map((row) => row.map(csvCell).join(",")).join("\r\n")}`
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8" })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement("a")
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  // Give the browser time to start reading the local object URL.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}
