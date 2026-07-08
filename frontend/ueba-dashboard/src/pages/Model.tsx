import {
    Box,
    Button,
    Chip,
    CircularProgress,
    Divider,
    Grid,
    Paper,
    Skeleton,
    Stack,
    Typography,
} from "@mui/material";
import {
    AutoMode as RetrainIcon,
    CheckCircle as ActiveIcon,
} from "@mui/icons-material";
import { useState } from "react";
import EChartsReact from "echarts-for-react";

import StatCard from "../components/common/StatCard";
import EmptyState from "../components/common/EmptyState";
import type { ModelVersion } from "../types/ueba";
import { useModel, useModelVersions } from "../hooks/useModel";
import { triggerRetrain } from "../mocks/model.mock";

function VersionChart({ versions }: { versions: ModelVersion[] }) {
    const labels = versions.map((v) => v.version).reverse();
    const accuracy = versions.map((v) => v.accuracy).reverse();
    const fpRate = versions.map((v) => v.falsePositiveRate).reverse();

    const option = {
        tooltip: { trigger: "axis" },
        legend: { data: ["Precisión (%)", "Falsos positivos (%)"], textStyle: { color: "rgba(255,255,255,0.7)" } },
        grid: { left: "5%", right: "5%", bottom: "10%", containLabel: true },
        xAxis: {
            type: "category",
            data: labels,
            axisLabel: { color: "rgba(255,255,255,0.7)", fontSize: 11 },
            axisLine: { lineStyle: { color: "rgba(255,255,255,0.2)" } },
        },
        yAxis: {
            type: "value",
            min: 0,
            max: 100,
            axisLabel: { color: "rgba(255,255,255,0.7)", fontSize: 11 },
            splitLine: { lineStyle: { color: "rgba(255,255,255,0.1)" } },
        },
        series: [
            {
                name: "Precisión (%)",
                type: "line",
                data: accuracy,
                smooth: true,
                itemStyle: { color: "#22c55e" },
                lineStyle: { color: "#22c55e", width: 2 },
                areaStyle: { color: "rgba(34,197,94,0.1)" },
            },
            {
                name: "Falsos positivos (%)",
                type: "line",
                data: fpRate,
                smooth: true,
                itemStyle: { color: "#ef4444" },
                lineStyle: { color: "#ef4444", width: 2 },
                areaStyle: { color: "rgba(239,68,68,0.1)" },
            },
        ],
    };

    return (
        <EChartsReact
            option={option}
            style={{ width: "100%", height: "280px" }}
            opts={{ renderer: "svg" }}
        />
    );
}

export default function Model() {
    const { data: model, isLoading: modelLoading, isError: modelError } = useModel();
    const { data: versions, isLoading: versionsLoading } = useModelVersions();
    const [retraining, setRetraining] = useState(false);
    const [retrainMessage, setRetrainMessage] = useState<string | null>(null);

    const handleRetrain = async () => {
        setRetraining(true);
        setRetrainMessage(null);
        const result = await triggerRetrain();
        setRetraining(false);
        setRetrainMessage(result.message);
    };

    if (modelError) {
        return (
            <EmptyState
                title="Error al cargar el modelo"
                description="No se pudo obtener la información del modelo de IA."
            />
        );
    }

    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 0.5, fontWeight: 700 }}>
                    Panel del Modelo IA
                </Typography>
                <Typography color="text.secondary">
                    Estado del modelo de detección de anomalías y configuración de reentrenamiento.
                </Typography>
            </Box>

            {/* Status card */}
            {modelLoading ? (
                <Skeleton variant="rounded" height={100} />
            ) : (
                <Paper sx={{ p: 2.5, display: "flex", alignItems: "center", gap: 2, flexWrap: "wrap" }}>
                    <ActiveIcon sx={{ color: "success.main", fontSize: 32 }} />
                    <Box sx={{ flexGrow: 1 }}>
                        <Stack direction="row" alignItems="center" spacing={1.5}>
                            <Typography variant="h6">{model!.algorithm}</Typography>
                            <Chip
                                label={model!.status === "active" ? "Activo" : model!.status === "training" ? "Entrenando" : "Pendiente"}
                                color={model!.status === "active" ? "success" : "warning"}
                                size="small"
                            />
                            <Chip label={`v${model!.version}`} variant="outlined" size="small" />
                        </Stack>
                        <Typography variant="body2" color="text.secondary">
                            Último entrenamiento: {model!.lastRetrain} · Próximo: {model!.nextRetrain}
                        </Typography>
                    </Box>
                </Paper>
            )}

            {/* Metric cards */}
            {modelLoading ? (
                <Grid container spacing={3}>
                    {[0, 1, 2, 3].map((i) => <Grid key={i} size={{ xs: 12, sm: 6, md: 3 }}><Skeleton variant="rounded" height={110} /></Grid>)}
                </Grid>
            ) : (
                <Grid container spacing={3}>
                    <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                        <StatCard title="Precisión del modelo" value={`${model!.accuracy}%`} description="Medida sobre conjunto de validación" />
                    </Grid>
                    <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                        <StatCard title="Falsos positivos" value={`${model!.falsePositiveRate}%`} description="Alertas a revisar manualmente" />
                    </Grid>
                    <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                        <StatCard title="Eventos de entrenamiento" value={model!.trainingEvents} description="Volumen del último ciclo" />
                    </Grid>
                    <Grid size={{ xs: 12, sm: 6, md: 3 }}>
                        <StatCard title="Versión activa" value={`v${model!.version}`} description={`Próximo reentrenamiento: ${model!.nextRetrain}`} />
                    </Grid>
                </Grid>
            )}

            {/* Versions chart */}
            <Paper sx={{ p: 3 }}>
                <Typography variant="h6" sx={{ mb: 0.5 }}>Métricas por versión</Typography>
                <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
                    Evolución de precisión y tasa de falsos positivos a través de las últimas versiones.
                </Typography>
                {versionsLoading ? (
                    <Skeleton variant="rounded" height={280} />
                ) : (
                    <VersionChart versions={versions!} />
                )}
            </Paper>

            <Divider />

            {/* Retrain action */}
            <Paper sx={{ p: 3 }}>
                <Stack spacing={2}>
                    <Box>
                        <Typography variant="h6">Reentrenamiento manual</Typography>
                        <Typography variant="body2" color="text.secondary">
                            Fuerza un ciclo de reentrenamiento con los eventos más recientes. El proceso se encola y ejecuta en segundo plano.
                        </Typography>
                    </Box>
                    <Stack direction="row" alignItems="center" spacing={2}>
                        <Button
                            variant="contained"
                            startIcon={retraining ? <CircularProgress size={16} color="inherit" /> : <RetrainIcon />}
                            onClick={handleRetrain}
                            disabled={retraining}
                        >
                            {retraining ? "Encolando reentrenamiento…" : "Reentrenar ahora"}
                        </Button>
                        {retrainMessage && (
                            <Typography variant="body2" color="success.main">
                                ✓ {retrainMessage}
                            </Typography>
                        )}
                    </Stack>
                </Stack>
            </Paper>
        </Stack>
    );
}