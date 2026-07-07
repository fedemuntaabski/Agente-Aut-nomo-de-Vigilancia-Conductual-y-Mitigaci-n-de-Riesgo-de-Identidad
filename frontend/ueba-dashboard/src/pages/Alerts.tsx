import {
    Box,
    Chip,
    Paper,
    Stack,
    Typography
} from "@mui/material";

import DataTable from "../components/tables/DataTable";
import type { Column } from "../types";
import { alertItems } from "../data/uebaMock";
import type { AlertItem } from "../types/ueba";

export default function Alerts() {
    const columns: Column<AlertItem>[] = [
        {
            id: "user",
            label: "Usuario"
        },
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
            id: "severity",
            label: "Severidad",
            render: (item) => <Chip label={item.severity} color={item.severity === "Crítica" ? "error" : item.severity === "Alta" ? "warning" : "info"} size="small" />
        },
        {
            id: "status",
            label: "Estado",
            render: (item) => <Chip label={item.status} color={item.status === "Nueva" ? "error" : item.status === "Investigando" ? "warning" : "success"} size="small" variant="outlined" />
        }
    ];

    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 1 }}>
                    Alertas
                </Typography>
                <Typography color="text.secondary">
                    Central de eventos con estados Nueva, Investigando y Resuelta.
                </Typography>
            </Box>

            <Paper sx={{ p: 3 }}>
                <Stack spacing={2}>
                    <Typography variant="h6">Tabla de alertas</Typography>
                    <DataTable columns={columns} data={alertItems} keyExtractor={(item) => item.id} />
                </Stack>
            </Paper>
        </Stack>
    );
}