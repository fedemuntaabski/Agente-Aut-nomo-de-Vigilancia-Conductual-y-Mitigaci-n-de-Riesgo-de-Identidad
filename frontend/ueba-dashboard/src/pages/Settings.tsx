import {
    Box,
    Button,
    FormControlLabel,
    Grid,
    Paper,
    Stack,
    Switch,
    TextField,
    Typography
} from "@mui/material";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";

import { defaultScoreSettings } from "../data/uebaMock";
import type { ScoreSettingFormValues } from "../types/ueba";

const settingsSchema = z.object({
    alertThreshold: z.number().min(0).max(100),
    criticalThreshold: z.number().min(0).max(100),
    lowScoreActions: z.object({
        alert: z.boolean(),
        block: z.boolean(),
        mfa: z.boolean()
    })
});

export default function Settings() {
    const {
        control,
        register,
        handleSubmit,
        formState: { errors }
    } = useForm<ScoreSettingFormValues>({
        resolver: zodResolver(settingsSchema),
        defaultValues: defaultScoreSettings
    });

    const onSubmit = (values: ScoreSettingFormValues) => {
        void values;
    };

    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 1 }}>
                    Configuración
                </Typography>
                <Typography color="text.secondary">
                    Parámetros de umbral y acciones automáticas ante score bajo.
                </Typography>
            </Box>

            <Paper sx={{ p: 3 }}>
                <Stack component="form" spacing={3} onSubmit={handleSubmit(onSubmit)}>
                    <Box>
                        <Typography variant="h6" sx={{ mb: 2 }}>
                            Umbrales de alerta
                        </Typography>
                        <Grid container spacing={3}>
                            <Grid size={{ xs: 12, md: 6 }}>
                                <TextField
                                    label="Umbral de alerta"
                                    type="number"
                                    fullWidth
                                    error={Boolean(errors.alertThreshold)}
                                    helperText={errors.alertThreshold?.message ?? "Score a partir del cual se genera una alerta"}
                                    {...register("alertThreshold", { valueAsNumber: true })}
                                />
                            </Grid>
                            <Grid size={{ xs: 12, md: 6 }}>
                                <TextField
                                    label="Umbral crítico"
                                    type="number"
                                    fullWidth
                                    error={Boolean(errors.criticalThreshold)}
                                    helperText={errors.criticalThreshold?.message ?? "Score a partir del cual el caso se considera crítico"}
                                    {...register("criticalThreshold", { valueAsNumber: true })}
                                />
                            </Grid>
                        </Grid>
                    </Box>

                    <Box>
                        <Typography variant="h6" sx={{ mb: 2 }}>
                            Acciones para score bajo
                        </Typography>
                        <Controller
                            control={control}
                            name="lowScoreActions.alert"
                            render={({ field }) => (
                                <FormControlLabel
                                    control={<Switch checked={field.value} onChange={(_, checked) => field.onChange(checked)} />}
                                    label="Alertar"
                                />
                            )}
                        />
                        <Controller
                            control={control}
                            name="lowScoreActions.block"
                            render={({ field }) => (
                                <FormControlLabel
                                    control={<Switch checked={field.value} onChange={(_, checked) => field.onChange(checked)} />}
                                    label="Bloquear"
                                />
                            )}
                        />
                        <Controller
                            control={control}
                            name="lowScoreActions.mfa"
                            render={({ field }) => (
                                <FormControlLabel
                                    control={<Switch checked={field.value} onChange={(_, checked) => field.onChange(checked)} />}
                                    label="Solicitar MFA"
                                />
                            )}
                        />
                    </Box>

                    <Button type="submit" variant="contained" sx={{ alignSelf: "flex-start" }}>
                        Guardar configuración
                    </Button>
                </Stack>
            </Paper>
        </Stack>
    );
}