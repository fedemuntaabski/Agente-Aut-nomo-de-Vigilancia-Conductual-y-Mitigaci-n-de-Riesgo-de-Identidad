import {
    Box,
    Typography,
    Button
} from "@mui/material";
import React from "react";


interface Props {
    /** Icono a mostrar (componente MUI Icon) */
    icon?: React.ReactNode;
    /** Título del estado vacío */
    title: string;
    /** Descripción adicional */
    description?: string;
    /** Acción opcional (botón) */
    action?: {
        label: string;
        onClick: () => void;
    };
}


export default function EmptyState({
    icon,
    title,
    description,
    action
}: Props) {

    return (
        <Box
            sx={{
                display: "flex",
                flexDirection: "column",
                alignItems: "center",
                justifyContent: "center",
                py: 8,
                px: 3,
                minHeight: "300px"
            }}
        >
            {icon && (
                <Box
                    sx={{
                        mb: 2,
                        color: "action.disabled",
                        fontSize: "3rem",
                        display: "flex"
                    }}
                >
                    {icon}
                </Box>
            )}

            <Typography
                variant="h6"
                sx={{
                    mb: 1,
                    fontWeight: 600
                }}
            >
                {title}
            </Typography>

            {description && (
                <Typography
                    variant="body2"
                    color="textSecondary"
                    sx={{
                        mb: 3,
                        maxWidth: "300px",
                        textAlign: "center"
                    }}
                >
                    {description}
                </Typography>
            )}

            {action && (
                <Button
                    variant="contained"
                    color="primary"
                    onClick={action.onClick}
                >
                    {action.label}
                </Button>
            )}
        </Box>
    );
}
