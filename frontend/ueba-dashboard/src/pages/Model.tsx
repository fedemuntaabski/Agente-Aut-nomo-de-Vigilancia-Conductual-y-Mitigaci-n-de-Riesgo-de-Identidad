import {
    Box,
    Button,
    Grid,
    Paper,
    Stack,
    Typography
} from "@mui/material";

import StatCard from "../components/common/StatCard";
import { modelMetrics } from "../data/uebaMock";

export default function Model() {
    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 1 }}>
                    Modelo IA
                </Typography>
                <Typography color="text.secondary">
                    Métricas del modelo y preparación para el flujo de reentrenamiento.
                </Typography>
            </Box>

            <Grid container spacing={3}>
                {modelMetrics.map((metric) => (
                    <Grid key={metric.label} size={{ xs: 12, md: 6, lg: 4 }}>
                        <StatCard
                            title={metric.label}
                            value={metric.value}
                            description={metric.description}
                        />
                    </Grid>
                ))}
            </Grid>

            <Paper sx={{ p: 3 }}>
                <Stack spacing={2}>
                    <Box>
                        <Typography variant="h6">Entrenamiento del modelo</Typography>
                        <Typography variant="body2" color="text.secondary">
                            Reentrenamiento programado con datos recientes y revisión de precisión antes de desplegar cambios.
                        </Typography>
                    </Box>

                    <Button variant="contained" sx={{ alignSelf: "flex-start" }}>
                        Reentrenar modelo
                    </Button>
                </Stack>
            </Paper>
        </Stack>
    );
}