import {
    Box,
    Chip,
    Grid,
    Paper,
    Stack,
    Typography
} from "@mui/material";
import { useParams } from "react-router-dom";

import RiskGauge from "../components/charts/RiskGauge";
import ScoreHistoryChart from "../components/charts/ScoreHistoryChart";
import StatusBadge from "../components/common/StatusBadge";
import DataTable from "../components/tables/DataTable";
import EmptyState from "../components/common/EmptyState";
import { userDetailRecords } from "../data/uebaMock";
import type { Column } from "../types";

type UserDetailEvent = {
    date: string;
    event: string;
    impact: string;
};

export default function UserDetail() {
    const params = useParams();
    const user = userDetailRecords.find((record) => record.id === params.id);

    const columns: Column<UserDetailEvent>[] = [
        {
            id: "date",
            label: "Fecha"
        },
        {
            id: "event",
            label: "Evento",
            minWidth: 260
        },
        {
            id: "impact",
            label: "Impacto",
            align: "right",
            render: (item) => <Chip label={item.impact} color="warning" size="small" />
        }
    ];

    if (!user) {
        return (
            <EmptyState
                title="Usuario no encontrado"
                description="No existe un detalle preparado para este identificador."
            />
        );
    }

    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 1 }}>
                    {user.name}
                </Typography>
                <Typography color="text.secondary">
                    Detalle preparado para navegación desde la tabla de usuarios.
                </Typography>
            </Box>

            <Grid container spacing={3}>
                <Grid size={{ xs: 12, md: 6 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Stack spacing={2}>
                            <Box>
                                <Typography variant="h6">Información del usuario</Typography>
                                <Typography variant="body2" color="text.secondary">
                                    Contexto operativo y último acceso.
                                </Typography>
                            </Box>
                            <Stack spacing={1.5}>
                                <Typography><strong>Nombre:</strong> {user.name}</Typography>
                                <Typography><strong>Rol:</strong> {user.role}</Typography>
                                <Typography><strong>Dispositivo principal:</strong> {user.primaryDevice}</Typography>
                                <Typography><strong>Última conexión:</strong> {user.lastConnection}</Typography>
                                <Typography><strong>Departamento:</strong> {user.department}</Typography>
                                <StatusBadge status={user.status} sx={{ width: "fit-content" }} />
                            </Stack>
                        </Stack>
                    </Paper>
                </Grid>

                <Grid size={{ xs: 12, md: 6 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Stack spacing={2}>
                            <Box>
                                <Typography variant="h6">Score actual</Typography>
                                <Typography variant="body2" color="text.secondary">
                                    Nivel de riesgo en el momento actual.
                                </Typography>
                            </Box>
                            <RiskGauge score={user.score} label="User risk" height={260} />
                        </Stack>
                    </Paper>
                </Grid>
            </Grid>

            <Grid container spacing={3}>
                <Grid size={{ xs: 12, lg: 7 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Stack spacing={2}>
                            <Box>
                                <Typography variant="h6">Historial del score</Typography>
                                <Typography variant="body2" color="text.secondary">
                                    Evolución reciente del comportamiento del usuario.
                                </Typography>
                            </Box>
                            <ScoreHistoryChart data={user.history} height={300} seriesName={user.name} />
                        </Stack>
                    </Paper>
                </Grid>

                <Grid size={{ xs: 12, lg: 5 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Stack spacing={2}>
                            <Box>
                                <Typography variant="h6">Explicación del score</Typography>
                                <Typography variant="body2" color="text.secondary">
                                    Factores negativos observados en la evaluación reciente.
                                </Typography>
                            </Box>
                            <Stack spacing={1}>
                                {user.scoreExplanation.map((item) => (
                                    <Chip key={item} label={item} color="error" variant="outlined" />
                                ))}
                            </Stack>
                        </Stack>
                    </Paper>
                </Grid>
            </Grid>

            <Paper sx={{ p: 3 }}>
                <Stack spacing={2}>
                    <Box>
                        <Typography variant="h6">Eventos recientes</Typography>
                        <Typography variant="body2" color="text.secondary">
                            Actividad que contribuyó al score actual.
                        </Typography>
                    </Box>
                    <DataTable
                        columns={columns}
                        data={user.recentEvents as UserDetailEvent[]}
                        keyExtractor={(item) => `${item.date}-${item.event}`}
                    />
                </Stack>
            </Paper>
        </Stack>
    );
}