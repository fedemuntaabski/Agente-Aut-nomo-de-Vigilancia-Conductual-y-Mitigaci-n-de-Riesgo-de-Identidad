import {
    Chip,
    type ChipProps
} from "@mui/material";
import type { StatusType } from "../../types";


interface Props extends Partial<ChipProps> {
    /** Estado: NORMAL, WARNING o CRITICAL */
    status: StatusType;
    /** Tamaño del badge (opcional) */
    size?: "small" | "medium";
}


export default function StatusBadge({
    status,
    size = "medium",
    ...chipProps
}: Props) {

    const config: Record<StatusType, { label: string; color: ChipProps["color"] }> = {
        NORMAL: {
            label: "Normal",
            color: "success"
        },
        WARNING: {
            label: "Advertencia",
            color: "warning"
        },
        CRITICAL: {
            label: "Crítico",
            color: "error"
        }
    };


    return (
        <Chip
            label={config[status].label}
            color={config[status].color}
            size={size}
            {...chipProps}
        />
    );
}