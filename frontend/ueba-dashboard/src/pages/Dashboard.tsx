import {
    Box,
    Grid,
    Paper,
    Stack,
    Typography
} from "@mui/material";

import StatCard from "../components/common/StatCard";
import DataTable from "../components/tables/DataTable";
import StatusBadge from "../components/common/StatusBadge";
import ScoreHistoryChart from "../components/charts/ScoreHistoryChart";
import type { Column } from "../types";
import {
    dashboardSummaryMetrics,
    riskHistory,
    topRiskUsers
} from "../data/uebaMock";
import type { UserRiskItem } from "../types/ueba";

export default function Dashboard() {
    const columns: Column<UserRiskItem>[] = [
        {
            id: "name",
            label: "Usuario",
            minWidth: 220,
            render: (item) => (
                <Stack spacing={0.25}>
                    <Typography sx={{ fontWeight: 600 }}>{item.name}</Typography>
                    <Typography variant="body2" color="text.secondary">
                        @{item.username} · {item.department}
                    </Typography>
                </Stack>
            )
        },
        {
            id: "score",
            label: "Score",
            align: "right",
            format: (value) => `${value}%`
        },
        {
            id: "status",
            label: "Estado",
            render: (item) => <StatusBadge status={item.status} />
        },
        {
            id: "lastActivity",
            label: "Última actividad"
        }
    ];

    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 1 }}>
                    Dashboard UEBA
                </Typography>
                <Typography color="text.secondary">
                    Resumen general del comportamiento, alertas activas y evolución del riesgo.
                </Typography>
            </Box>

            <Grid container spacing={3}>
                {dashboardSummaryMetrics.map((metric) => (
                    <Grid key={metric.label} size={{ xs: 12, sm: 6, md: 3 }}>
                        <StatCard
                            title={metric.label}
                            value={metric.value}
                            description={metric.description}
                        />
                    </Grid>
                ))}
            </Grid>

            <Grid container spacing={3}>
                <Grid size={{ xs: 12, lg: 7 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Stack spacing={2}>
                            <Box>
                                <Typography variant="h6">Usuarios con mayor riesgo</Typography>
                                <Typography variant="body2" color="text.secondary">
                                    Cuentas con mayor prioridad de revisión.
                                </Typography>
                            </Box>
                            <DataTable
                                columns={columns}
                                data={topRiskUsers}
                                keyExtractor={(item) => item.id}
                            />
                        </Stack>
                    </Paper>
                </Grid>

                <Grid size={{ xs: 12, lg: 5 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Stack spacing={2}>
                            <Box>
                                <Typography variant="h6">Evolución del riesgo</Typography>
                                <Typography variant="body2" color="text.secondary">
                                    Tendencia histórica agregada del score global.
                                </Typography>
                            </Box>
                            <ScoreHistoryChart data={riskHistory} height={320} />
                        </Stack>
                    </Paper>
                </Grid>
            </Grid>
        </Stack>
    );
}