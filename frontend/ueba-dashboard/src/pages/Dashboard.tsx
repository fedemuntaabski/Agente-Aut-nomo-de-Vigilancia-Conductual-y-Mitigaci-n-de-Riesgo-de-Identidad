import {
    Box,
    Grid,
    Paper,
    Skeleton,
    Stack,
    Typography,
} from "@mui/material";
import {
    PeopleAlt as PeopleIcon,
    Warning as WarningIcon,
    NotificationsActive as AlertsIcon,
    TrendingUp as ScoreIcon,
} from "@mui/icons-material";
import { useNavigate } from "react-router-dom";

import StatCard from "../components/common/StatCard";
import DataTable from "../components/tables/DataTable";
import StatusBadge from "../components/common/StatusBadge";
import ScoreHistoryChart from "../components/charts/ScoreHistoryChart";
import EmptyState from "../components/common/EmptyState";
import type { Column } from "../types";
import type { UserRiskItem } from "../types/ueba";
import { useDashboard } from "../hooks/useDashboard";

const ICONS: Record<string, React.ReactNode> = {
    total_users: <PeopleIcon />,
    critical_users: <WarningIcon />,
    active_alerts: <AlertsIcon />,
    avg_score: <ScoreIcon />,
};

const TOP_RISK_COLUMNS: Column<UserRiskItem>[] = [
    {
        id: "name",
        label: "Usuario",
        minWidth: 180,
        render: (item) => (
            <Stack spacing={0.25}>
                <Typography sx={{ fontWeight: 600, fontSize: "0.9rem" }}>{item.name}</Typography>
                <Typography variant="body2" color="text.secondary">
                    @{item.username} · {item.department}
                </Typography>
            </Stack>
        ),
    },
    {
        id: "score",
        label: "Score",
        align: "right",
        minWidth: 70,
        render: (item) => (
            <Typography sx={{ fontWeight: 700, color: item.score <= 33 ? "error.main" : "warning.main" }}>
                {item.score}
            </Typography>
        ),
    },
    {
        id: "status",
        label: "Estado",
        render: (item) => <StatusBadge status={item.status} size="small" />,
    },
    {
        id: "lastActivity",
        label: "Última actividad",
    },
];

function MetricSkeletons() {
    return (
        <Grid container spacing={3}>
            {[0, 1, 2, 3].map((i) => (
                <Grid key={i} size={{ xs: 12, sm: 6, md: 3 }}>
                    <Skeleton variant="rounded" height={110} />
                </Grid>
            ))}
        </Grid>
    );
}

export default function Dashboard() {
    const navigate = useNavigate();
    const { data, isLoading, isError } = useDashboard();

    if (isError) {
        return (
            <EmptyState
                title="Error al cargar el dashboard"
                description="No se pudo obtener la información. Intenta recargar la página."
            />
        );
    }

    return (
        <Stack spacing={3}>
            {/* Page header */}
            <Box>
                <Typography variant="h4" sx={{ mb: 0.5, fontWeight: 700 }}>
                    Dashboard UEBA
                </Typography>
                <Typography color="text.secondary">
                    Resumen general del comportamiento, alertas activas y evolución del riesgo.
                </Typography>
            </Box>

            {/* KPI cards */}
            {isLoading ? (
                <MetricSkeletons />
            ) : (
                <Grid container spacing={3}>
                    {data!.metrics.map((metric) => (
                        <Grid key={metric.id} size={{ xs: 12, sm: 6, md: 3 }}>
                            <StatCard
                                title={metric.label}
                                value={metric.value}
                                description={metric.description}
                                icon={ICONS[metric.id]}
                                trend={metric.trend}
                            />
                        </Grid>
                    ))}
                </Grid>
            )}

            {/* Charts + Top risk */}
            <Grid container spacing={3}>
                {/* Top-risk users table */}
                <Grid size={{ xs: 12, lg: 7 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Stack spacing={2}>
                            <Box>
                                <Typography variant="h6">Usuarios con mayor riesgo</Typography>
                                <Typography variant="body2" color="text.secondary">
                                    Cuentas prioritarias ordenadas por score de confianza ascendente.
                                </Typography>
                            </Box>
                            {isLoading ? (
                                <Stack spacing={1}>
                                    {[0, 1, 2].map((i) => <Skeleton key={i} variant="rounded" height={52} />)}
                                </Stack>
                            ) : (
                                <DataTable
                                    columns={TOP_RISK_COLUMNS}
                                    data={data!.topRiskUsers}
                                    keyExtractor={(item) => item.id}
                                    onRowClick={(item) => navigate(`/users/${item.id}`)}
                                />
                            )}
                        </Stack>
                    </Paper>
                </Grid>

                {/* Org score over time */}
                <Grid size={{ xs: 12, lg: 5 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Stack spacing={2}>
                            <Box>
                                <Typography variant="h6">Score global (últimos 7 días)</Typography>
                                <Typography variant="body2" color="text.secondary">
                                    Promedio de confianza de toda la organización.
                                </Typography>
                            </Box>
                            {isLoading ? (
                                <Skeleton variant="rounded" height={320} />
                            ) : (
                                <ScoreHistoryChart
                                    data={data!.orgRiskHistory}
                                    height={320}
                                    seriesName="Score global"
                                />
                            )}
                        </Stack>
                    </Paper>
                </Grid>
            </Grid>
        </Stack>
    );
}