export const ROUTE_PATHS = {
    dashboard: "/",
    users: "/users",
    userDetail: "/users/:id",
    alerts: "/alerts",
    model: "/model",
    settings: "/settings"
} as const;

export const NAV_ITEMS = [
    {
        name: "Dashboard",
        path: ROUTE_PATHS.dashboard
    },
    {
        name: "Usuarios",
        path: ROUTE_PATHS.users
    },
    {
        name: "Alertas",
        path: ROUTE_PATHS.alerts
    },
    {
        name: "Modelo IA",
        path: ROUTE_PATHS.model
    },
    {
        name: "Configuración",
        path: ROUTE_PATHS.settings
    }
] as const;