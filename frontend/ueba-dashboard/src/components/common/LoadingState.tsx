import {
    Box,
    CircularProgress,
    Typography,
    Skeleton
} from "@mui/material";


interface Props {
    /** Mensaje de carga opcional */
    message?: string;
    /** Si es true, ocupa altura completa */
    fullHeight?: boolean;
    /** Tipo de indicador: spinner o skeleton */
    variant?: "spinner" | "skeleton";
    /** Número de líneas skeleton a mostrar (si variant="skeleton") */
    skeletonLines?: number;
}


export default function LoadingState({
    message,
    fullHeight = false,
    variant = "spinner",
    skeletonLines = 3
}: Props) {

    if (variant === "skeleton") {
        return (
            <Box sx={{ p: 2 }}>
                {Array.from({ length: skeletonLines }).map((_, idx) => (
                    <Skeleton
                        key={idx}
                        variant="text"
                        height={40}
                        sx={{ mb: idx < skeletonLines - 1 ? 2 : 0 }}
                    />
                ))}
            </Box>
        );
    }

    return (
        <Box
            sx={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
                py: 6,
                px: 3,
                minHeight: fullHeight ? "calc(100vh - 200px)" : "auto"
            }}
        >
            <CircularProgress
                sx={{
                    mb: 2
                }}
            />

            {message && (
                <Typography
                    variant="body2"
                    color="textSecondary"
                >
                    {message}
                </Typography>
            )}
        </Box>
    );
}
