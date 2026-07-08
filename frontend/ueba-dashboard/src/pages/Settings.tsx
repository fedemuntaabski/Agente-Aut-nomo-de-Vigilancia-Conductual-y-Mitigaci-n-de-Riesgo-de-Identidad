import {
    Box,
    Button,
    Chip,
    CircularProgress,
    Divider,
    Grid,
    Paper,
    Skeleton,
    Slider,
    Stack,
    Switch,
    FormControlLabel,
    Typography,
} from "@mui/material";
import { Save as SaveIcon, RestartAlt as ResetIcon } from "@mui/icons-material";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";

import { DEFAULT_SCORE_SETTINGS, CANONICAL_USERS } from "../data/uebaMock";
import type { ScoreSettingFormValues } from "../types/ueba";
import EmptyState from "../components/common/EmptyState";

const settingsSchema = z
    .object({
        criticalMax: z.number().min(0).max(99),
        warningMax: z.number().min(1).max(100),
        actions: z.object({
            onWarning: z.object({
                alert: z.boolean(),
                notify: z.boolean(),
                restrict: z.boolean(),
            }),
            onCritical: z.object({
                alert: z.boolean(),
                notify: z.boolean(),
                restrict: z.boolean(),
                block: z.boolean(),
            }),
        }),
    })
    .refine((data) => data.criticalMax < data.warningMax, {
        message: "El umbral crítico debe ser menor que el umbral de advertencia",
        path: ["criticalMax"],
    });

function ThresholdPreview({ criticalMax, warningMax }: { criticalMax: number; warningMax: number }) {
    const critical = CANONICAL_USERS.filter((u) => u.score <= criticalMax).length;
    const warning = CANONICAL_USERS.filter((u) => u.score > criticalMax && u.score <= warningMax).length;
    const normal = CANONICAL_USERS.filter((u) => u.score > warningMax).length;

    return (
        <Paper variant="outlined" sx={{ p: 2, borderRadius: 2 }}>
            <Typography variant="subtitle2" sx={{ mb: 1.5 }}>
                Impacto de los umbrales actuales (muestra de 10 usuarios)
            </Typography>
            <Stack direction="row" spacing={1.5} flexWrap="wrap">
                <Chip label={`${critical} crítico${critical !== 1 ? "s" : ""}`} color="error" size="small" />
                <Chip label={`${warning} advertencia${warning !== 1 ? "s" : ""}`} color="warning" size="small" />
                <Chip label={`${normal} normal${normal !== 1 ? "es" : ""}`} color="success" size="small" />
            </Stack>
        </Paper>
    );
}

export default function Settings() {
    const [saved, setSaved] = useState(false);

    const {
        control,
        handleSubmit,
        watch,
        reset,
        formState: { errors, isSubmitting },
    } = useForm<ScoreSettingFormValues>({
        resolver: zodResolver(settingsSchema),
        defaultValues: DEFAULT_SCORE_SETTINGS,
    });

    const criticalMax = watch("criticalMax");
    const warningMax = watch("warningMax");

    const onSubmit = async (values: ScoreSettingFormValues) => {
        // Mock save: simulate network delay
        await new Promise((r) => setTimeout(r, 800));
        console.info("[mock] Settings saved:", values);
        setSaved(true);
        setTimeout(() => setSaved(false), 3000);
    };

    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 0.5, fontWeight: 700 }}>
                    Umbrales y Acciones
                </Typography>
                <Typography color="text.secondary">
                    Define los rangos de score de confianza y las acciones automáticas por nivel.
                </Typography>
            </Box>

            <Stack component="form" spacing={3} onSubmit={handleSubmit(onSubmit)}>
                {/* Threshold sliders */}
                <Paper sx={{ p: 3 }}>
                    <Typography variant="h6" sx={{ mb: 3 }}>Umbrales de riesgo</Typography>

                    <Grid container spacing={4}>
                        <Grid size={{ xs: 12, md: 6 }}>
                            <Typography variant="subtitle2" sx={{ mb: 1 }}>
                                Umbral crítico (score ≤ valor → CRITICAL)
                            </Typography>
                            <Controller
                                control={control}
                                name="criticalMax"
                                render={({ field }) => (
                                    <Slider
                                        {...field}
                                        min={0}
                                        max={99}
                                        step={1}
                                        valueLabelDisplay="on"
                                        onChange={(_, v) => field.onChange(v as number)}
                                        sx={{ color: "error.main", mt: 3 }}
                                    />
                                )}
                            />
                            {errors.criticalMax && (
                                <Typography variant="caption" color="error">
                                    {errors.criticalMax.message}
                                </Typography>
                            )}
                        </Grid>

                        <Grid size={{ xs: 12, md: 6 }}>
                            <Typography variant="subtitle2" sx={{ mb: 1 }}>
                                Umbral advertencia (score ≤ valor → WARNING)
                            </Typography>
                            <Controller
                                control={control}
                                name="warningMax"
                                render={({ field }) => (
                                    <Slider
                                        {...field}
                                        min={1}
                                        max={100}
                                        step={1}
                                        valueLabelDisplay="on"
                                        onChange={(_, v) => field.onChange(v as number)}
                                        sx={{ color: "warning.main", mt: 3 }}
                                    />
                                )}
                            />
                        </Grid>
                    </Grid>

                    <Box sx={{ mt: 2 }}>
                        <ThresholdPreview criticalMax={criticalMax} warningMax={warningMax} />
                    </Box>
                </Paper>

                {/* Actions per level */}
                <Paper sx={{ p: 3 }}>
                    <Typography variant="h6" sx={{ mb: 2 }}>Acciones automáticas</Typography>

                    <Grid container spacing={3}>
                        <Grid size={{ xs: 12, md: 6 }}>
                            <Typography variant="subtitle2" sx={{ mb: 1.5, color: "warning.main" }}>
                                Nivel de Advertencia (WARNING)
                            </Typography>
                            <Stack>
                                {(["alert", "notify", "restrict"] as const).map((key) => (
                                    <Controller
                                        key={key}
                                        control={control}
                                        name={`actions.onWarning.${key}`}
                                        render={({ field }) => (
                                            <FormControlLabel
                                                control={
                                                    <Switch
                                                        checked={field.value}
                                                        onChange={(_, v) => field.onChange(v)}
                                                        color="warning"
                                                    />
                                                }
                                                label={{ alert: "Generar alerta", notify: "Notificar al supervisor", restrict: "Restringir accesos" }[key]}
                                            />
                                        )}
                                    />
                                ))}
                            </Stack>
                        </Grid>

                        <Grid size={{ xs: 12, md: 6 }}>
                            <Typography variant="subtitle2" sx={{ mb: 1.5, color: "error.main" }}>
                                Nivel Crítico (CRITICAL)
                            </Typography>
                            <Stack>
                                {(["alert", "notify", "restrict", "block"] as const).map((key) => (
                                    <Controller
                                        key={key}
                                        control={control}
                                        name={`actions.onCritical.${key}`}
                                        render={({ field }) => (
                                            <FormControlLabel
                                                control={
                                                    <Switch
                                                        checked={field.value}
                                                        onChange={(_, v) => field.onChange(v)}
                                                        color="error"
                                                    />
                                                }
                                                label={
                                                    { alert: "Generar alerta crítica", notify: "Notificar al supervisor", restrict: "Restringir accesos", block: "Bloquear cuenta" }[key]
                                                }
                                            />
                                        )}
                                    />
                                ))}
                            </Stack>
                        </Grid>
                    </Grid>
                </Paper>

                <Divider />

                <Stack direction="row" spacing={2} alignItems="center">
                    <Button
                        type="submit"
                        variant="contained"
                        startIcon={isSubmitting ? <CircularProgress size={16} color="inherit" /> : <SaveIcon />}
                        disabled={isSubmitting}
                    >
                        {isSubmitting ? "Guardando…" : "Guardar configuración"}
                    </Button>
                    <Button
                        variant="outlined"
                        startIcon={<ResetIcon />}
                        onClick={() => reset(DEFAULT_SCORE_SETTINGS)}
                        disabled={isSubmitting}
                    >
                        Restablecer valores por defecto
                    </Button>
                    {saved && (
                        <Typography variant="body2" color="success.main">
                            ✓ Configuración guardada correctamente
                        </Typography>
                    )}
                </Stack>
            </Stack>
        </Stack>
    );
}