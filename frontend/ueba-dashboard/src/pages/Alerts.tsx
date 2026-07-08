import {
    Box,
    Chip,
    Collapse,
    Divider,
    Grid,
    IconButton,
    InputAdornment,
    Paper,
    Skeleton,
    Stack,
    TextField,
    Typography,
} from "@mui/material";
import {
    Search as SearchIcon,
    ExpandMore as ExpandMoreIcon,
    ExpandLess as ExpandLessIcon,
} from "@mui/icons-material";
import { useState, useMemo } from "react";

import EmptyState from "../components/common/EmptyState";
import type { AlertItem, AlertSeverity, AlertStatus } from "../types/ueba";
import { useAlerts } from "../hooks/useAlerts";

const SEVERITY_FILTERS: (AlertSeverity | "ALL")[] = ["ALL", "Crítica", "Alta", "Media", "Baja"];
const STATUS_FILTERS: (AlertStatus | "ALL")[] = ["ALL", "Nueva", "Investigando", "Resuelta"];

function SeverityChip({ severity }: { severity: AlertSeverity }) {
    const color =
        severity === "Crítica" ? "error" :
        severity === "Alta"    ? "warning" :
        severity === "Media"   ? "info" : "default";
    return <Chip label={severity} size="small" color={color} />;
}

function StatusChip({ status }: { status: AlertStatus }) {
    const color =
        status === "Nueva"        ? "error" :
        status === "Investigando" ? "warning" : "success";
    return <Chip label={status} size="small" variant="outlined" color={color} />;
}

function AlertRow({ alert }: { alert: AlertItem }) {
    const [expanded, setExpanded] = useState(false);

    return (
        <Box>
            <Stack
                direction="row"
                alignItems="center"
                spacing={2}
                sx={{
                    px: 2,
                    py: 1.5,
                    cursor: "pointer",
                    borderRadius: 1,
                    "&:hover": { backgroundColor: "action.hover" },
                }}
                onClick={() => setExpanded((v) => !v)}
            >
                {/* Severity + event */}
                <Box sx={{ minWidth: 90 }}>
                    <SeverityChip severity={alert.severity} />
                </Box>
                <Box sx={{ flexGrow: 1, minWidth: 0 }}>
                    <Typography variant="body2" sx={{ fontWeight: 600 }} noWrap>
                        {alert.event}
                    </Typography>
                    <Typography variant="caption" color="text.secondary">
                        {alert.user} · {alert.date}
                    </Typography>
                </Box>
                <Box sx={{ minWidth: 110 }}>
                    <StatusChip status={alert.status} />
                </Box>
                <Typography variant="caption" color="text.secondary" sx={{ minWidth: 60, textAlign: "right" }}>
                    Score: {alert.scoreAtTime}
                </Typography>
                <IconButton size="small">
                    {expanded ? <ExpandLessIcon fontSize="small" /> : <ExpandMoreIcon fontSize="small" />}
                </IconButton>
            </Stack>

            <Collapse in={expanded} unmountOnExit>
                <Box sx={{ px: 2, pb: 2, pt: 0.5 }}>
                    <Paper variant="outlined" sx={{ p: 2, borderRadius: 1.5 }}>
                        <Stack spacing={1}>
                            {alert.details && (
                                <Typography variant="body2">{alert.details}</Typography>
                            )}
                            {alert.actionTaken && (
                                <Box>
                                    <Typography variant="caption" color="text.secondary">Acción tomada</Typography>
                                    <Typography variant="body2" sx={{ mt: 0.25 }}>{alert.actionTaken}</Typography>
                                </Box>
                            )}
                        </Stack>
                    </Paper>
                </Box>
            </Collapse>

            <Divider sx={{ borderColor: "rgba(255,255,255,0.05)" }} />
        </Box>
    );
}

export default function Alerts() {
    const { data: alerts, isLoading, isError } = useAlerts();

    const [search, setSearch] = useState("");
    const [severityFilter, setSeverityFilter] = useState<AlertSeverity | "ALL">("ALL");
    const [statusFilter, setStatusFilter] = useState<AlertStatus | "ALL">("ALL");

    const filtered = useMemo(() => {
        if (!alerts) return [];
        return alerts.filter((a) => {
            const matchSearch =
                search === "" ||
                a.user.toLowerCase().includes(search.toLowerCase()) ||
                a.event.toLowerCase().includes(search.toLowerCase());
            const matchSeverity = severityFilter === "ALL" || a.severity === severityFilter;
            const matchStatus = statusFilter === "ALL" || a.status === statusFilter;
            return matchSearch && matchSeverity && matchStatus;
        });
    }, [alerts, search, severityFilter, statusFilter]);

    if (isError) {
        return (
            <EmptyState
                title="Error al cargar alertas"
                description="No se pudieron obtener las alertas del sistema."
            />
        );
    }

    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 0.5, fontWeight: 700 }}>
                    Centro de Alertas
                </Typography>
                <Typography color="text.secondary">
                    {isLoading ? "Cargando…" : `${filtered.length} alerta${filtered.length !== 1 ? "s" : ""} encontrada${filtered.length !== 1 ? "s" : ""}`}
                </Typography>
            </Box>

            <Paper sx={{ p: 3 }}>
                <Stack spacing={2}>
                    {/* Search */}
                    <TextField
                        placeholder="Buscar por usuario o evento…"
                        value={search}
                        onChange={(e) => setSearch(e.target.value)}
                        fullWidth
                        size="small"
                        slotProps={{
                            input: {
                                startAdornment: (
                                    <InputAdornment position="start">
                                        <SearchIcon fontSize="small" />
                                    </InputAdornment>
                                ),
                            },
                        }}
                    />

                    {/* Filters */}
                    <Grid container spacing={1.5}>
                        <Grid size={{ xs: 12, sm: 6 }}>
                            <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: "block" }}>
                                Severidad
                            </Typography>
                            <Stack direction="row" spacing={0.75} flexWrap="wrap">
                                {SEVERITY_FILTERS.map((s) => (
                                    <Chip
                                        key={s}
                                        label={s === "ALL" ? "Todas" : s}
                                        size="small"
                                        variant={severityFilter === s ? "filled" : "outlined"}
                                        color={severityFilter === s ? "primary" : "default"}
                                        onClick={() => setSeverityFilter(s)}
                                        sx={{ cursor: "pointer" }}
                                    />
                                ))}
                            </Stack>
                        </Grid>
                        <Grid size={{ xs: 12, sm: 6 }}>
                            <Typography variant="caption" color="text.secondary" sx={{ mb: 0.5, display: "block" }}>
                                Estado
                            </Typography>
                            <Stack direction="row" spacing={0.75} flexWrap="wrap">
                                {STATUS_FILTERS.map((s) => (
                                    <Chip
                                        key={s}
                                        label={s === "ALL" ? "Todos" : s}
                                        size="small"
                                        variant={statusFilter === s ? "filled" : "outlined"}
                                        color={statusFilter === s ? "secondary" : "default"}
                                        onClick={() => setStatusFilter(s)}
                                        sx={{ cursor: "pointer" }}
                                    />
                                ))}
                            </Stack>
                        </Grid>
                    </Grid>

                    <Divider />

                    {/* Alert list */}
                    {isLoading ? (
                        <Stack spacing={1}>
                            {[0, 1, 2, 3, 4].map((i) => (
                                <Skeleton key={i} variant="rounded" height={56} />
                            ))}
                        </Stack>
                    ) : filtered.length === 0 ? (
                        <EmptyState
                            title="Sin alertas"
                            description="No hay alertas que coincidan con los filtros aplicados."
                        />
                    ) : (
                        <Box>
                            {filtered.map((alert) => (
                                <AlertRow key={alert.id} alert={alert} />
                            ))}
                        </Box>
                    )}
                </Stack>
            </Paper>
        </Stack>
    );
}