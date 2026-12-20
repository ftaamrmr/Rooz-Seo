import { Link } from "@tanstack/react-router"

import { useLanguage } from "@/components/LanguageProvider"
import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  const { language } = useLanguage()
  const content = (
    <span
      className={cn(
        "flex items-center gap-2.5",
        variant === "responsive" &&
          "group-data-[collapsible=icon]:justify-center",
        className,
      )}
    >
      <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-primary text-sm font-bold text-primary-foreground shadow-sm">
        R
      </span>
      {variant !== "icon" && (
        <span className="flex flex-col leading-tight group-data-[collapsible=icon]:hidden">
          <span className="font-semibold tracking-tight">Rooz SEO</span>
          <span className="text-[10px] text-muted-foreground">
            {language === "ar" ? "ذكاء المتاجر" : "Store intelligence"}
          </span>
        </span>
      )}
    </span>
  )

  if (!asLink) {
    return content
  }

  return <Link to="/">{content}</Link>
}
