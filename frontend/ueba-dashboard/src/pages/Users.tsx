import {
    Box,
    Chip,
    Grid,
    InputAdornment,
    Paper,
    Skeleton,
    Stack,
    TextField,
    Typography,
} from "@mui/material";
import { Search as SearchIcon } from "@mui/icons-material";
import { useState, useMemo } from "react";
import { useNavigate } from "react-router-dom";

import DataTable from "../components/tables/DataTable";
import StatusBadge from "../components/common/StatusBadge";
import EmptyState from "../components/common/EmptyState";
import type { Column } from "../types";
import type { UserRiskItem, StatusType } from "../types/ueba";
import { useUsers } from "../hooks/useUsers";

const DEPARTMENTS = ["Todos", "TI", "Finanzas", "Operaciones", "RRHH", "Ventas", "Legal"];
const RISK_FILTERS: { label: string; value: StatusType | "ALL" }[] = [
    { label: "Todos", value: "ALL" },
    { label: "Crítico", value: "CRITICAL" },
    { label: "Advertencia", value: "WARNING" },
    { label: "Normal", value: "NORMAL" },
];

const COLUMNS: Column<UserRiskItem>[] = [
    {
        id: "name",
        label: "Usuario",
        minWidth: 200,
        render: (item) => (
            <Stack spacing={0.25}>
                <Typography sx={{ fontWeight: 600, fontSize: "0.9rem" }}>{item.name}</Typography>
                <Typography variant="body2" color="text.secondary">@{item.username}</Typography>
            </Stack>
        ),
    },
    { id: "department", label: "Departamento", minWidth: 120 },
    {
        id: "score",
        label: "Score actual",
        align: "right",
        minWidth: 90,
        render: (item) => (
            <Typography sx={{ fontWeight: 700, color: item.score <= 33 ? "error.main" : item.score <= 65 ? "warning.main" : "success.main" }}>
                {item.score}
            </Typography>
        ),
    },
    {
        id: "trend",
        label: "Tendencia",
        align: "center",
        render: (item) => (
            <Typography sx={{ fontSize: "1.1rem" }}>
                {item.trend === "up" ? "↑" : item.trend === "down" ? "↓" : "→"}
            </Typography>
        ),
    },
    {
        id: "status",
        label: "Nivel de riesgo",
        render: (item) => <StatusBadge status={item.status} size="small" />,
    },
    { id: "lastActivity", label: "Última actividad", minWidth: 140 },
];

export default function Users() {
    const navigate = useNavigate();
    const { data: users, isLoading, isError } = useUsers();

    const [search, setSearch] = useState("");
    const [deptFilter, setDeptFilter] = useState("Todos");
    const [riskFilter, setRiskFilter] = useState<StatusType | "ALL">("ALL");
    const [page, setPage] = useState(0);
    const [rowsPerPage, setRowsPerPage] = useState(10);

    const filtered = useMemo(() => {
        if (!users) return [];
        return users.filter((u) => {
            const matchSearch =
                search === "" ||
                u.name.toLowerCase().includes(search.toLowerCase()) ||
                u.username.toLowerCase().includes(search.toLowerCase()) ||
                u.department.toLowerCase().includes(search.toLowerCase());
            const matchDept = deptFilter === "Todos" || u.department === deptFilter;
            const matchRisk = riskFilter === "ALL" || u.status === riskFilter;
            return matchSearch && matchDept && matchRisk;
        });
    }, [users, search, deptFilter, riskFilter]);

    const paginated = useMemo(
        () => filtered.slice(page * rowsPerPage, page * rowsPerPage + rowsPerPage),
        [filtered, page, rowsPerPage]
    );

    if (isError) {
        return (
            <EmptyState
                title="Error al cargar usuarios"
                description="No se pudo obtener la lista de usuarios."
            />
        );
    }

    return (
        <Stack spacing={3}>
            <Box>
                <Typography variant="h4" sx={{ mb: 0.5, fontWeight: 700 }}>
                    Usuarios monitoreados
                </Typography>
                <Typography color="text.secondary">
                    {isLoading ? "Cargando…" : `${filtered.length} usuario${filtered.length !== 1 ? "s" : ""} encontrado${filtered.length !== 1 ? "s" : ""}`}
                </Typography>
            </Box>

            <Paper sx={{ p: 3 }}>
                <Stack spacing={2}>
                    {/* Search */}
                    <TextField
                        placeholder="Buscar por nombre, usuario o departamento…"
                        value={search}
                        onChange={(e) => { setSearch(e.target.value); setPage(0); }}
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
                    <Grid container spacing={1}>
                        <Grid size="auto">
                            <Stack direction="row" spacing={0.75} flexWrap="wrap">
                                {RISK_FILTERS.map((f) => (
                                    <Chip
                                        key={f.value}
                                        label={f.label}
                                        size="small"
                                        variant={riskFilter === f.value ? "filled" : "outlined"}
                                        color={riskFilter === f.value ? "primary" : "default"}
                                        onClick={() => { setRiskFilter(f.value); setPage(0); }}
                                        sx={{ cursor: "pointer" }}
                                    />
                                ))}
                            </Stack>
                        </Grid>
                        <Grid size="auto">
                            <Stack direction="row" spacing={0.75} flexWrap="wrap">
                                {DEPARTMENTS.map((d) => (
                                    <Chip
                                        key={d}
                                        label={d}
                                        size="small"
                                        variant={deptFilter === d ? "filled" : "outlined"}
                                        color={deptFilter === d ? "secondary" : "default"}
                                        onClick={() => { setDeptFilter(d); setPage(0); }}
                                        sx={{ cursor: "pointer" }}
                                    />
                                ))}
                            </Stack>
                        </Grid>
                    </Grid>

                    {/* Table */}
                    {isLoading ? (
                        <Stack spacing={1}>
                            {[0, 1, 2, 3, 4].map((i) => (
                                <Skeleton key={i} variant="rounded" height={56} />
                            ))}
                        </Stack>
                    ) : (
                        <DataTable
                            columns={COLUMNS}
                            data={paginated}
                            keyExtractor={(item) => item.id}
                            emptyMessage="No hay usuarios que coincidan con los filtros aplicados."
                            page={page}
                            rowsPerPage={rowsPerPage}
                            onPageChange={(_, newPage) => setPage(newPage)}
                            onRowsPerPageChange={(e) => {
                                setRowsPerPage(parseInt(e.target.value, 10));
                                setPage(0);
                            }}
                            onRowClick={(item) => navigate(`/users/${item.id}`)}
                        />
                    )}
                </Stack>
            </Paper>
        </Stack>
    );
}
