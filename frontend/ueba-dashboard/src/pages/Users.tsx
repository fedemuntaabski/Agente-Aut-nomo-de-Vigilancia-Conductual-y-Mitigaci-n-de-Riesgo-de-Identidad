import {
    Box,
    Paper,
    Stack,
    TextField,
    Typography
} from "@mui/material";
import { useNavigate } from "react-router-dom";

import DataTable from "../components/tables/DataTable";
import StatusBadge from "../components/common/StatusBadge";
import type { Column } from "../types";
import { usersTableData } from "../data/uebaMock";
import type { UserRiskItem } from "../types/ueba";

export default function Users() {
    const navigate = useNavigate();

    const columns: Column<UserRiskItem>[] = [
        {
            id: "name",
            label: "Nombre",
            minWidth: 220,
            render: (item) => (
                <Stack spacing={0.25}>
                    <Typography sx={{ fontWeight: 600 }}>{item.name}</Typography>
                    <Typography variant="body2" color="text.secondary">
                        @{item.username}
                    </Typography>
                </Stack>
            )
        },
        {
            id: "username",
            label: "Usuario"
        },
        {
            id: "department",
            label: "Departamento"
        },
        {
            id: "score",
            label: "Score actual",
            align: "right",
            format: (value) => `${value}%`
        },
        {
            id: "status",
            label: "Nivel de riesgo",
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
                    Usuarios
                </Typography>
                <Typography color="text.secondary">
                    Tabla preparada para búsqueda, filtros y ordenamiento futuro.
                </Typography>
            </Box>

            <Paper sx={{ p: 3 }}>
                <Stack spacing={2}>
                    <TextField
                        label="Buscar usuarios"
                        placeholder="Nombre, usuario o departamento"
                        fullWidth
                        disabled
                        helperText="La búsqueda se conectará en la siguiente iteración"
                    />

                    <DataTable
                        columns={columns}
                        data={usersTableData}
                        keyExtractor={(item) => item.id}
                        onRowClick={(item) => {
                            navigate(`/users/${item.id}`);
                        }}
                    />
                </Stack>
            </Paper>
        </Stack>
    );
}
