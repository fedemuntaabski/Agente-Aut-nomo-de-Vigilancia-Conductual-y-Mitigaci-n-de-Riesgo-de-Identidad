import {
    Table,
    TableBody,
    TableCell,
    TableContainer,
    TableHead,
    TableRow,
    Paper,
    Box,
    TablePagination
} from "@mui/material";
import type { Column } from "../../types";
import EmptyState from "../common/EmptyState";
import LoadingState from "../common/LoadingState";


interface Props<T> {
    /** Definición de columnas */
    columns: Column<T>[];
    /** Datos a mostrar */
    data: T[];
    /** Identificador único para cada fila */
    keyExtractor: (item: T, index: number) => string | number;
    /** Estado de carga */
    loading?: boolean;
    /** Mensaje cuando no hay datos */
    emptyMessage?: string;
    /** Mensaje de error si existe */
    errorMessage?: string;
    /** Número de filas por página (preparado para paginación futura) */
    rowsPerPage?: number;
    /** Página actual (preparado para paginación futura) */
    page?: number;
    /** Callback para cambio de página (preparado para paginación futura) */
    onPageChange?: (event: unknown, newPage: number) => void;
    /** Callback para cambio de filas por página (preparado para paginación futura) */
    onRowsPerPageChange?: (event: React.ChangeEvent<HTMLInputElement>) => void;
    /** Callback para seleccionar una fila (preparado para navegación futura) */
    onRowClick?: (item: T) => void;
}


export default function DataTable<T>({
    columns,
    data,
    keyExtractor,
    loading = false,
    emptyMessage = 'No hay datos disponibles',
    errorMessage,
    rowsPerPage = 10,
    page = 0,
    onPageChange,
    onRowsPerPageChange,
    onRowClick
}: Props<T>) {

    // Mostrar estado de carga
    if (loading) {
        return <LoadingState message="Cargando datos..." />;
    }

    // Mostrar mensaje de error
    if (errorMessage) {
        return (
            <EmptyState
                title="Error al cargar datos"
                description={errorMessage}
            />
        );
    }

    // Mostrar estado vacío
    if (data.length === 0) {
        return (
            <EmptyState
                title="Sin datos"
                description={emptyMessage}
            />
        );
    }

    return (
        <Box>
            <TableContainer component={Paper}>
                <Table>
                    <TableHead>
                        <TableRow sx={{ backgroundColor: 'action.hover' }}>
                            {columns.map((column) => (
                                <TableCell
                                    key={String(column.id)}
                                    align={column.align || 'left'}
                                    sx={{
                                        minWidth: column.minWidth || 'auto',
                                        fontWeight: 600,
                                        color: 'textPrimary'
                                    }}
                                >
                                    {column.label}
                                </TableCell>
                            ))}
                        </TableRow>
                    </TableHead>
                    <TableBody>
                        {data.map((item, index) => (
                            <TableRow
                                key={keyExtractor(item, index)}
                                sx={{
                                    cursor: onRowClick ? 'pointer' : 'default',
                                    '&:hover': {
                                        backgroundColor: 'action.hover'
                                    }
                                }}
                                onClick={onRowClick ? () => onRowClick(item) : undefined}
                            >
                                {columns.map((column) => {
                                    const value = item[column.id as keyof T];
                                    const formattedValue: React.ReactNode = column.render
                                        ? column.render(item)
                                        : column.format
                                            ? column.format(value)
                                            : String(value);

                                    return (
                                        <TableCell
                                            key={String(column.id)}
                                            align={column.align || 'left'}
                                        >
                                            {formattedValue}
                                        </TableCell>
                                    );
                                })}
                            </TableRow>
                        ))}
                    </TableBody>
                </Table>
            </TableContainer>

            {onPageChange && (
                <TablePagination
                    rowsPerPageOptions={[5, 10, 25, 50]}
                    component="div"
                    count={data.length}
                    rowsPerPage={rowsPerPage}
                    page={page}
                    onPageChange={onPageChange}
                    onRowsPerPageChange={onRowsPerPageChange}
                />
            )}
        </Box>
    );
}
