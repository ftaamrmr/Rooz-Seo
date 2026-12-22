import { createContext, useContext, useEffect, useState } from "react"

export type Language = "ar" | "en"

const translations = {
  ar: {
    dashboard: "لوحة التحكم",
    stores: "متاجري",
    audits: "تدقيق SEO",
    technical: "SEO التقني",
    products: "SEO المنتجات",
    geo: "تحسين الظهور في الذكاء الاصطناعي",
    recommendations: "التوصيات",
    integrations: "الربط",
    reports: "التقارير",
    subscription: "الاشتراك",
    settings: "الإعدادات",
    platformAdmin: "إدارة المنصة",
    soon: "قريباً",
    appearance: "المظهر",
    light: "فاتح",
    dark: "داكن",
    system: "النظام",
    language: "اللغة",
    welcome: "مرحباً بعودتك",
    dashboardDescription: "نظرة واضحة على متاجرك وخطوتك التالية.",
    addStore: "إضافة متجر",
    totalStores: "المتاجر",
    platform: "المنصة",
    latestActivity: "متاجرك",
    noStoresTitle: "أضف متجرك للبدء",
    noStoresDescription:
      "أضف اسم المتجر ونطاقه. الربط المباشر بسلة غير متاح بعد.",
    setupStore: "إعداد متجري",
    openAudit: "فحص المتجر",
    approvalPending: "بانتظار اعتماد النطاق",
    approvalGranted: "النطاق معتمد للفحص",
    phaseOne: "المرحلة الأولى",
    phaseOneDescription:
      "إعداد المتاجر والحسابات جاهز. ستظهر بيانات التدقيق هنا بعد إطلاق ميزة التدقيق.",
    auditUnavailable: "التدقيق الآلي غير متاح بعد",
    createAccount: "إعداد حساب متجرك",
    onboardingDescription:
      "أدخل اسم نشاطك ومعلومات متجرك. لن نطلب أذونات أو بيانات عملاء.",
    accountName: "اسم النشاط",
    storeName: "اسم المتجر",
    domain: "نطاق المتجر",
    domainHint: "مثال: store.example.com",
    platformSalla: "سلة",
    continue: "إضافة المتجر",
    saving: "جارٍ الحفظ...",
    cancel: "إلغاء",
    loading: "جارٍ التحميل...",
    retry: "إعادة المحاولة",
    storesDescription: "إدارة المتاجر المضافة إلى حساب نشاطك.",
    noStoresYet: "لا توجد متاجر بعد.",
    errorTitle: "تعذر تحميل البيانات",
    networkError: "تعذر الاتصال بالخدمة. حاول مرة أخرى.",
    adminDescription: "إدارة ومراجعة بيانات المنصة.",
    users: "المستخدمون",
    plans: "الخطط",
    jobs: "المهام الخلفية",
    errors: "أخطاء التطبيق",
    auditLogs: "سجل التدقيق",
    noRecords: "لا توجد سجلات بعد.",
    user: "المستخدم",
    status: "الحالة",
    created: "تاريخ الإنشاء",
    role: "الدور",
    owner: "مالك",
    member: "عضو",
    freePlan: "مجانية",
    signOut: "تسجيل الخروج",
    userSettings: "إعدادات الحساب",
    appName: "روز SEO",
    onboardingError: "تعذر حفظ بيانات المتجر. تحقق من النطاق وحاول مجدداً.",
    loginTitle: "تسجيل الدخول إلى حسابك",
    email: "البريد الإلكتروني",
    password: "كلمة المرور",
    passwordRequired: "يرجى إدخال كلمة المرور",
    forgotPassword: "نسيت كلمة المرور؟",
    logIn: "تسجيل الدخول",
    noAccount: "ليس لديك حساب؟",
    signUp: "إنشاء حساب",
    signupTitle: "أنشئ حسابك",
    fullName: "الاسم الكامل",
    confirmPassword: "تأكيد كلمة المرور",
    haveAccount: "لديك حساب بالفعل؟",
    passwordMinimum: "يجب أن تتكون كلمة المرور من 8 أحرف على الأقل",
    confirmRequired: "يرجى تأكيد كلمة المرور",
    passwordMismatch: "كلمتا المرور غير متطابقتين",
    emailInvalid: "أدخل بريداً إلكترونياً صالحاً",
    nameRequired: "الاسم الكامل مطلوب",
    recoveryTitle: "استعادة كلمة المرور",
    resetTitle: "تغيير كلمة المرور",
    newPassword: "كلمة المرور الجديدة",
    authContinue: "متابعة",
    rememberPassword: "تذكرت كلمة المرور؟",
    recoverySuccess: "إذا كان البريد مسجلاً، سنرسل رابط استعادة كلمة المرور",
    profile: "ملفي الشخصي",
    dangerZone: "إجراءات حساسة",
    settingsDescription: "إدارة معلومات حسابك وإعداداته.",
  },
  en: {
    dashboard: "Dashboard",
    stores: "My Stores",
    audits: "SEO Audits",
    technical: "Technical SEO",
    products: "Product SEO",
    geo: "GEO",
    recommendations: "Recommendations",
    integrations: "Integrations",
    reports: "Reports",
    subscription: "Subscription",
    settings: "Settings",
    platformAdmin: "Platform Admin",
    soon: "Soon",
    appearance: "Appearance",
    light: "Light",
    dark: "Dark",
    system: "System",
    language: "Language",
    welcome: "Welcome back",
    dashboardDescription: "A clear view of your stores and what comes next.",
    addStore: "Add a store",
    totalStores: "Stores",
    platform: "Platform",
    latestActivity: "Your stores",
    noStoresTitle: "Start with your store",
    noStoresDescription:
      "Add your store name and domain. Direct Salla connection is not available yet.",
    setupStore: "Set up my store",
    openAudit: "Inspect store",
    approvalPending: "Domain approval pending",
    approvalGranted: "Domain approved for auditing",
    phaseOne: "Phase 1",
    phaseOneDescription:
      "Store and account setup is ready. Audit data will appear here when auditing is released.",
    auditUnavailable: "Automated audits are not available yet",
    createAccount: "Set up your store account",
    onboardingDescription:
      "Enter your business and store details. We do not request permissions or customer data.",
    accountName: "Business name",
    storeName: "Store name",
    domain: "Store domain",
    domainHint: "For example: store.example.com",
    platformSalla: "Salla",
    continue: "Add store",
    saving: "Saving...",
    cancel: "Cancel",
    loading: "Loading...",
    retry: "Try again",
    storesDescription: "Manage the stores added to your business account.",
    noStoresYet: "No stores yet.",
    errorTitle: "We couldn't load this data",
    networkError: "The service could not be reached. Please try again.",
    adminDescription: "Manage and review platform records.",
    users: "Users",
    plans: "Plans",
    jobs: "Background jobs",
    errors: "Application errors",
    auditLogs: "Audit log",
    noRecords: "No records yet.",
    user: "User",
    status: "Status",
    created: "Created",
    role: "Role",
    owner: "Owner",
    member: "Member",
    freePlan: "Free",
    signOut: "Sign out",
    userSettings: "Account settings",
    appName: "Rooz SEO",
    onboardingError:
      "Could not save your store. Check the domain and try again.",
    loginTitle: "Log in to your account",
    email: "Email",
    password: "Password",
    passwordRequired: "Password is required",
    forgotPassword: "Forgot password?",
    logIn: "Log in",
    noAccount: "Don't have an account?",
    signUp: "Sign up",
    signupTitle: "Create your account",
    fullName: "Full name",
    confirmPassword: "Confirm password",
    haveAccount: "Already have an account?",
    passwordMinimum: "Password must be at least 8 characters",
    confirmRequired: "Please confirm your password",
    passwordMismatch: "Passwords do not match",
    emailInvalid: "Enter a valid email address",
    nameRequired: "Full name is required",
    recoveryTitle: "Recover your password",
    resetTitle: "Reset your password",
    newPassword: "New password",
    authContinue: "Continue",
    rememberPassword: "Remember your password?",
    recoverySuccess:
      "If that email is registered, we sent a password recovery link",
    profile: "My profile",
    dangerZone: "Danger zone",
    settingsDescription: "Manage your account information and preferences.",
  },
} as const

export type TranslationKey = keyof typeof translations.ar

interface LanguageContextValue {
  language: Language
  setLanguage: (language: Language) => void
  t: (key: TranslationKey) => string
}

const LanguageContext = createContext<LanguageContextValue | null>(null)

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [language, setLanguage] = useState<Language>(() => {
    const saved = localStorage.getItem("rooz-language")
    return saved === "en" ? "en" : "ar"
  })

  useEffect(() => {
    document.documentElement.lang = language
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr"
    localStorage.setItem("rooz-language", language)
  }, [language])

  const value: LanguageContextValue = {
    language,
    setLanguage,
    t: (key) => translations[language][key],
  }

  return (
    <LanguageContext.Provider value={value}>
      {children}
    </LanguageContext.Provider>
  )
}

export function useLanguage() {
  const context = useContext(LanguageContext)
  if (!context) {
    throw new Error("useLanguage must be used within LanguageProvider")
  }
  return context
}

export function LanguageSwitcher() {
  const { language, setLanguage } = useLanguage()
  return (
    <button
      type="button"
      onClick={() => setLanguage(language === "ar" ? "en" : "ar")}
      className="rounded-full border border-border bg-background px-3 py-2 text-sm font-medium text-foreground transition hover:bg-muted"
      aria-label={
        language === "ar" ? "Switch to English" : "التغيير إلى العربية"
      }
    >
      {language === "ar" ? "English" : "العربية"}
    </button>
  )
}
