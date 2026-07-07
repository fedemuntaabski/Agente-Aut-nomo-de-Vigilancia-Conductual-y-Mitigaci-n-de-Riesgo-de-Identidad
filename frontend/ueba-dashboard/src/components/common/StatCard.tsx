import {
    Card,
    CardContent,
    Typography,
    Box
} from "@mui/material";
import React from "react";


interface Props {
    /** Título de la tarjeta */
    title: string;
    /** Valor principal a mostrar */
    value: string | number;
    /** Descripción opcional debajo del valor */
    description?: string;
    /** Icono opcional (componente MUI Icon) */
    icon?: React.ReactNode;
    /** Tendencia opcional (ej: "+12%" o "-5%") */
    trend?: {
        value: string;
        positive: boolean;
    };
}


export default function StatCard({
    title,
    value,
    description,
    icon,
    trend
}: Props) {

    return (
        <Card
            sx={{
                height: "100%",
                display: "flex",
                flexDirection: "column"
            }}
        >
            <CardContent>
                <Box
                    sx={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "flex-start",
                        mb: 2
                    }}
                >
                    <Typography
                        color="textSecondary"
                        sx={{ fontSize: "0.875rem" }}
                    >
                        {title}
                    </Typography>
                    {icon && (
                        <Box
                            sx={{
                                color: "primary.main",
                                display: "flex"
                            }}
                        >
                            {icon}
                        </Box>
                    )}
                </Box>

                <Box sx={{ mb: 1 }}>
                    <Typography
                        variant="h5"
                        sx={{
                            fontWeight: 600,
                            display: "inline-block"
                        }}
                    >
                        {value}
                    </Typography>
                    {trend && (
                        <Typography
                            sx={{
                                display: "inline-block",
                                ml: 1,
                                color: trend.positive ? "success.main" : "error.main",
                                fontSize: "0.875rem",
                                fontWeight: 500
                            }}
                        >
                            {trend.value}
                        </Typography>
                    )}
                </Box>

                {description && (
                    <Typography
                        variant="body2"
                        color="textSecondary"
                    >
                        {description}
                    </Typography>
                )}
            </CardContent>
        </Card>
    );
}