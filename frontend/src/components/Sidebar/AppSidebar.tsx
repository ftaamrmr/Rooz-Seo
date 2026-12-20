import {
  BarChart3,
  CreditCard,
  Gauge,
  Lightbulb,
  PackageSearch,
  Plug,
  ScanSearch,
  Settings,
  ShieldCheck,
  Sparkles,
  Store,
} from "lucide-react"

import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { useLanguage } from "@/components/LanguageProvider"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { type Item, Main } from "./Main"
import { User } from "./User"

export function AppSidebar() {
  const { user: currentUser } = useAuth()
  const { t, language } = useLanguage()

  const items: Item[] = [
    { icon: Gauge, title: t("dashboard"), path: "/" },
    { icon: Store, title: t("stores"), path: "/stores" },
    { icon: ScanSearch, title: t("audits"), path: "/", enabled: false },
    { icon: Settings, title: t("technical"), path: "/", enabled: false },
    { icon: PackageSearch, title: t("products"), path: "/", enabled: false },
    { icon: Sparkles, title: t("geo"), path: "/", enabled: false },
    {
      icon: Lightbulb,
      title: t("recommendations"),
      path: "/",
      enabled: false,
    },
    { icon: Plug, title: t("integrations"), path: "/", enabled: false },
    { icon: BarChart3, title: t("reports"), path: "/", enabled: false },
    { icon: CreditCard, title: t("subscription"), path: "/", enabled: false },
    { icon: Settings, title: t("settings"), path: "/settings" },
  ]
  if (currentUser?.is_superuser) {
    items.push({
      icon: ShieldCheck,
      title: t("platformAdmin"),
      path: "/admin",
    })
  }

  return (
    <Sidebar collapsible="icon" side={language === "ar" ? "right" : "left"}>
      <SidebarHeader className="px-4 py-5 group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" />
      </SidebarHeader>
      <SidebarContent>
        <Main items={items} />
      </SidebarContent>
      <SidebarFooter>
        <SidebarAppearance />
        <User user={currentUser} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
