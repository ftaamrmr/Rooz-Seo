import { Link } from "@tanstack/react-router"
import { useLanguage } from "@/components/LanguageProvider"
import { Button } from "@/components/ui/button"

const ErrorComponent = () => {
  const { language } = useLanguage()
  const isArabic = language === "ar"
  return (
    <div
      className="flex min-h-screen items-center justify-center flex-col p-4"
      data-testid="error-component"
    >
      <div className="flex items-center z-10">
        <div className="flex flex-col ml-4 items-center justify-center p-4">
          <span className="text-6xl md:text-8xl font-bold leading-none mb-4">
            Error
          </span>
          <span className="text-2xl font-bold mb-2">
            {isArabic ? "عذراً!" : "Oops!"}
          </span>
        </div>
      </div>

      <p className="text-lg text-muted-foreground mb-4 text-center z-10">
        {isArabic
          ? "حدث خطأ. يرجى المحاولة مرة أخرى."
          : "Something went wrong. Please try again."}
      </p>
      <Link to="/">
        <Button>{isArabic ? "العودة للرئيسية" : "Go Home"}</Button>
      </Link>
    </div>
  )
}

export default ErrorComponent
