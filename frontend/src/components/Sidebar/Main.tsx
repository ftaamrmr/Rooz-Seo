import { Link as RouterLink, useRouterState } from "@tanstack/react-router"
import type { LucideIcon } from "lucide-react"

import { useLanguage } from "@/components/LanguageProvider"
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"

export type Item = {
  icon: LucideIcon
  title: string
  path: string
  enabled?: boolean
}

interface MainProps {
  items: Item[]
}

export function Main({ items }: MainProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const { t } = useLanguage()
  const router = useRouterState()
  const currentPath = router.location.pathname

  const handleMenuClick = () => {
    if (isMobile) {
      setOpenMobile(false)
    }
  }

  return (
    <SidebarGroup>
      <SidebarGroupContent>
        <SidebarMenu>
          {items.map((item) => {
            const isActive = item.enabled !== false && currentPath === item.path

            return (
              <SidebarMenuItem key={item.title}>
                {item.enabled === false ? (
                  <SidebarMenuButton
                    tooltip={`${item.title} — ${t("soon")}`}
                    disabled
                    aria-label={`${item.title} — ${t("soon")}`}
                  >
                    <item.icon />
                    <span>{item.title}</span>
                    <span className="ms-auto text-[10px] text-muted-foreground">
                      {t("soon")}
                    </span>
                  </SidebarMenuButton>
                ) : (
                  <SidebarMenuButton
                    className="h-10 rounded-xl data-[active=true]:bg-sidebar-accent data-[active=true]:font-semibold data-[active=true]:text-sidebar-accent-foreground"
                    tooltip={item.title}
                    isActive={isActive}
                    asChild
                  >
                    <RouterLink to={item.path} onClick={handleMenuClick}>
                      <item.icon />
                      <span>{item.title}</span>
                    </RouterLink>
                  </SidebarMenuButton>
                )}
              </SidebarMenuItem>
            )
          })}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  )
}
