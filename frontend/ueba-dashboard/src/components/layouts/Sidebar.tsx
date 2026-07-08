import {
    Drawer,
    List,
    ListItem,
    ListItemButton,
    ListItemIcon,
    ListItemText,
    Typography,
    Box,
    Divider,
} from "@mui/material";
import {
    Dashboard as DashboardIcon,
    People as PeopleIcon,
    NotificationsActive as AlertsIcon,
    Psychology as ModelIcon,
    Settings as SettingsIcon,
    Shield as ShieldIcon,
} from "@mui/icons-material";
import { Link, useLocation } from "react-router-dom";
import { NAV_ITEMS } from "../../router/routes";

const SIDEBAR_WIDTH = 250;

const ICON_MAP: Record<string, React.ReactNode> = {
    Dashboard: <DashboardIcon />,
    Usuarios: <PeopleIcon />,
    Alertas: <AlertsIcon />,
    "Modelo IA": <ModelIcon />,
    Configuración: <SettingsIcon />,
};

export default function Sidebar() {
    const location = useLocation();

    const isActive = (path: string): boolean => {
        if (path === "/") return location.pathname === "/";
        return location.pathname.startsWith(path);
    };

    return (
        <Drawer
            variant="permanent"
            sx={{
                width: SIDEBAR_WIDTH,
                flexShrink: 0,
                "& .MuiDrawer-paper": {
                    width: SIDEBAR_WIDTH,
                    boxSizing: "border-box",
                    background: "#111827",
                    borderRight: "1px solid rgba(255,255,255,0.06)",
                    display: "flex",
                    flexDirection: "column",
                },
            }}
        >
            {/* Brand */}
            <Box sx={{ p: 3, pb: 2, display: "flex", alignItems: "center", gap: 1.5 }}>
                <ShieldIcon sx={{ color: "primary.main", fontSize: 28 }} />
                <Box>
                    <Typography variant="subtitle1" sx={{ fontWeight: 700, lineHeight: 1.2 }}>
                        UEBA Security
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                        Dashboard v0.1
                    </Typography>
                </Box>
            </Box>

            <Divider sx={{ borderColor: "rgba(255,255,255,0.06)" }} />

            {/* Navigation */}
            <List sx={{ px: 1.5, pt: 1.5, flexGrow: 1 }}>
                {NAV_ITEMS.map((item) => {
                    const active = isActive(item.path);
                    return (
                        <ListItem key={item.name} disablePadding sx={{ mb: 0.5 }}>
                            <ListItemButton
                                component={Link}
                                to={item.path}
                                selected={active}
                                sx={{
                                    borderRadius: 2,
                                    "&.Mui-selected": {
                                        backgroundColor: "rgba(56,189,248,0.12)",
                                        "& .MuiListItemIcon-root": { color: "primary.main" },
                                        "& .MuiListItemText-primary": {
                                            color: "primary.main",
                                            fontWeight: 600,
                                        },
                                    },
                                    "&.Mui-selected:hover": {
                                        backgroundColor: "rgba(56,189,248,0.18)",
                                    },
                                    "&:hover": {
                                        backgroundColor: "rgba(255,255,255,0.05)",
                                    },
                                }}
                            >
                                <ListItemIcon
                                    sx={{
                                        minWidth: 36,
                                        color: active ? "primary.main" : "text.secondary",
                                    }}
                                >
                                    {ICON_MAP[item.name]}
                                </ListItemIcon>
                                <ListItemText
                                    primary={item.name}
                                    slotProps={{
                                        primary: {
                                            sx: {
                                                fontSize: "0.9rem",
                                                color: active ? "primary.main" : "text.primary",
                                                fontWeight: active ? 600 : 400,
                                            },
                                        },
                                    }}
                                />
                            </ListItemButton>
                        </ListItem>
                    );
                })}
            </List>

            <Divider sx={{ borderColor: "rgba(255,255,255,0.06)" }} />
            <Box sx={{ p: 2 }}>
                <Typography variant="caption" color="text.disabled" sx={{ display: "block", textAlign: "center" }}>
                    Solo datos simulados
                </Typography>
            </Box>
        </Drawer>
    );
}