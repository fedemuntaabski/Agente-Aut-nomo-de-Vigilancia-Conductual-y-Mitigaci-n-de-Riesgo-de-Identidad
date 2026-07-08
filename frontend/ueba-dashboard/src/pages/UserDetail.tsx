import {
    Alert,
    Box,
    Button,
    Chip,
    Divider,
    Grid,
    Paper,
    Skeleton,
    Stack,
    Typography,
} from "@mui/material";
import {
    ArrowBack as BackIcon,
    Computer as DeviceIcon,
    LocationOn as LocationIcon,
    AccessTime as TimeIcon,
    TrendingDown as TrendDownIcon,
    TrendingUp as TrendUpIcon,
    TrendingFlat as TrendFlatIcon,
} from "@mui/icons-material";
import { useParams, useNavigate } from "react-router-dom";
import { format, parseISO } from "date-fns";
import { es } from "date-fns/locale";

import RiskGauge from "../components/charts/RiskGauge";
import ScoreHistoryChart from "../components/charts/ScoreHistoryChart";
import StatusBadge from "../components/common/StatusBadge";
import DataTable from "../components/tables/DataTable";
import EmptyState from "../components/common/EmptyState";
import type { Column } from "../types";
import type { AgentEvent, AlertItem } from "../types/ueba";
import { useUserDetail } from "../hooks/useUserDetail";

const EVENT_TYPE_LABELS: Record<AgentEvent["type"], string> = {
    login: "Inicio de sesión",
    process: "Proceso",
    file_access: "Acceso a archivo",
    network: "Red",
    usb: "USB",
    location: "Ubicación",
    auth_fail: "Fallo de autenticación",
};

const EVENT_COLUMNS: Column<AgentEvent>[] = [
    {
        id: "timestamp",
        label: "Fecha / Hora",
        minWidth: 150,
        render: (item) => {
            try {
                return (
                    <Typography variant="body2" sx={{ fontFamily: "monospace", fontSize: "0.82rem" }}>
                        {format(parseISO(item.timestamp), "dd/MM/yyyy HH:mm", { locale: es })}
                    </Typography>
                );
            } catch {
                return <Typography variant="body2">{item.timestamp}</Typography>;
            }
        },
    },
    {
        id: "type",
        label: "Tipo",
        minWidth: 120,
        render: (item) => (
            <Chip label={EVENT_TYPE_LABELS[item.type]} size="small" variant="outlined" />
        ),
    },
    {
        id: "description",
        label: "Descripción",
        minWidth: 260,
    },
    {
        id: "impact",
        label: "Impacto",
        align: "right",
        minWidth: 80,
        render: (item) =>
            item.impact === 0 ? (
                <Typography variant="body2" color="text.secondary">—</Typography>
            ) : (
                <Chip
                    label={`${item.impact > 0 ? "+" : ""}${item.impact}`}
                    size="small"
                    color={item.impact < 0 ? "error" : "success"}
                    variant="filled"
                />
            ),
    },
];

const ALERT_COLUMNS: Column<AlertItem>[] = [
    { id: "date", label: "Fecha", minWidth: 130 },
    { id: "event", label: "Evento", minWidth: 200 },
    {
        id: "severity",
        label: "Severidad",
        render: (item) => (
            <Chip
                label={item.severity}
                size="small"
                color={
                    item.severity === "Crítica" ? "error" :
                    item.severity === "Alta"    ? "warning" :
                    item.severity === "Media"   ? "info" : "default"
                }
            />
        ),
    },
    {
        id: "status",
        label: "Estado",
        render: (item) => (
            <Chip
                label={item.status}
                size="small"
                variant="outlined"
                color={
                    item.status === "Nueva"         ? "error" :
                    item.status === "Investigando"  ? "warning" : "success"
                }
            />
        ),
    },
    { id: "scoreAtTime", label: "Score", align: "right" },
];

function TrendIcon({ trend }: { trend: "up" | "down" | "stable" }) {
    if (trend === "up") return <TrendUpIcon sx={{ color: "success.main", fontSize: 18 }} />;
    if (trend === "down") return <TrendDownIcon sx={{ color: "error.main", fontSize: 18 }} />;
    return <TrendFlatIcon sx={{ color: "warning.main", fontSize: 18 }} />;
}

function DetailSkeleton() {
    return (
        <Stack spacing={3}>
            <Skeleton variant="rounded" height={48} width={300} />
            <Grid container spacing={3}>
                <Grid size={{ xs: 12, md: 6 }}><Skeleton variant="rounded" height={250} /></Grid>
                <Grid size={{ xs: 12, md: 6 }}><Skeleton variant="rounded" height={250} /></Grid>
            </Grid>
            <Skeleton variant="rounded" height={320} />
        </Stack>
    );
}

export default function UserDetail() {
    const { id } = useParams<{ id: string }>();
    const navigate = useNavigate();
    const { data: user, isLoading, isError } = useUserDetail(id);

    if (isLoading) return <DetailSkeleton />;

    if (isError || !user) {
        return (
            <EmptyState
                title="Usuario no encontrado"
                description="No existe un registro para este identificador."
                action={{ label: "← Volver a Usuarios", onClick: () => navigate("/users") }}
            />
        );
    }

    return (
        <Stack spacing={3}>
            {/* Back + header */}
            <Box>
                <Button
                    startIcon={<BackIcon />}
                    onClick={() => navigate("/users")}
                    sx={{ mb: 1, color: "text.secondary" }}
                    size="small"
                >
                    Volver a Usuarios
                </Button>
                <Stack direction="row" alignItems="center" spacing={2} flexWrap="wrap">
                    <Typography variant="h4" sx={{ fontWeight: 700 }}>{user.name}</Typography>
                    <StatusBadge status={user.status} />
                    <Stack direction="row" alignItems="center" spacing={0.5}>
                        <TrendIcon trend={user.trend} />
                        <Typography variant="body2" color="text.secondary">
                            {user.trend === "up" ? "Mejorando" : user.trend === "down" ? "Empeorando" : "Estable"}
                        </Typography>
                    </Stack>
                </Stack>
                <Typography color="text.secondary" sx={{ mt: 0.5 }}>
                    @{user.username} · {user.department} · {user.role}
                </Typography>
            </Box>

            {/* Info card + Gauge */}
            <Grid container spacing={3}>
                <Grid size={{ xs: 12, md: 6 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Typography variant="h6" sx={{ mb: 2 }}>Información del usuario</Typography>
                        <Stack spacing={1.5} divider={<Divider />}>
                            <Stack direction="row" alignItems="center" spacing={1}>
                                <DeviceIcon fontSize="small" sx={{ color: "text.secondary" }} />
                                <Typography variant="body2" color="text.secondary" sx={{ minWidth: 130 }}>Dispositivo principal</Typography>
                                <Typography variant="body2">{user.primaryDevice}</Typography>
                            </Stack>
                            <Stack direction="row" alignItems="center" spacing={1}>
                                <TimeIcon fontSize="small" sx={{ color: "text.secondary" }} />
                                <Typography variant="body2" color="text.secondary" sx={{ minWidth: 130 }}>Última conexión</Typography>
                                <Typography variant="body2">{user.lastConnection}</Typography>
                            </Stack>
                            <Stack direction="row" alignItems="center" spacing={1}>
                                <LocationIcon fontSize="small" sx={{ color: "text.secondary" }} />
                                <Typography variant="body2" color="text.secondary" sx={{ minWidth: 130 }}>Email</Typography>
                                <Typography variant="body2">{user.email}</Typography>
                            </Stack>
                        </Stack>

                        {user.scoreExplanation.length > 0 && (
                            <Box sx={{ mt: 2.5 }}>
                                <Typography variant="subtitle2" sx={{ mb: 1, color: "error.main" }}>
                                    Factores de riesgo detectados
                                </Typography>
                                <Stack spacing={0.75}>
                                    {user.scoreExplanation.map((factor) => (
                                        <Alert
                                            key={factor}
                                            severity="warning"
                                            variant="outlined"
                                            sx={{ py: 0.5, "& .MuiAlert-message": { fontSize: "0.82rem" } }}
                                        >
                                            {factor}
                                        </Alert>
                                    ))}
                                </Stack>
                            </Box>
                        )}
                    </Paper>
                </Grid>

                <Grid size={{ xs: 12, md: 6 }}>
                    <Paper sx={{ p: 3, height: "100%" }}>
                        <Typography variant="h6" sx={{ mb: 1 }}>Score de confianza actual</Typography>
                        <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
                            0 = máximo riesgo · 100 = plena confianza
                        </Typography>
                        <RiskGauge score={user.score} label={user.name} height={260} />
                    </Paper>
                </Grid>
            </Grid>

            {/* Score history */}
            <Paper sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ mb: 0.5 }}>Historial del score (últimos 7 días)</Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                    Evolución del score de confianza. La tendencia descendente indica deterioro del comportamiento.
                </Typography>
                <ScoreHistoryChart data={user.history} height={280} seriesName={user.name} />
            </Paper>

            {/* Activity timeline */}
            <Paper sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ mb: 0.5 }}>Timeline de actividad</Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                    Eventos recientes con su impacto en el score de confianza.
                </Typography>
                <DataTable
                    columns={EVENT_COLUMNS}
                    data={user.recentEvents}
                    keyExtractor={(item) => item.id}
                    emptyMessage="Sin eventos recientes registrados para este usuario."
                />
            </Paper>

            {/* Alert history */}
            {user.alertHistory.length > 0 && (
                <Paper sx={{ p: 3 }}>
                    <Typography variant="h6" sx={{ mb: 0.5 }}>Historial de alertas</Typography>
                    <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                        Alertas generadas para este usuario.
                    </Typography>
                    <DataTable
                        columns={ALERT_COLUMNS}
                        data={user.alertHistory}
                        keyExtractor={(item) => item.id}
                    />
                </Paper>
            )}
        </Stack>
    );
}