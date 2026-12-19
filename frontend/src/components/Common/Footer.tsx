import { useLanguage } from "@/components/LanguageProvider"

export function Footer() {
  const currentYear = new Date().getFullYear()
  const { t } = useLanguage()

  return (
    <footer className="border-t px-6 py-4">
      <p className="text-center text-xs text-muted-foreground">
        {t("appName")} · {currentYear}
      </p>
    </footer>
  )
}
