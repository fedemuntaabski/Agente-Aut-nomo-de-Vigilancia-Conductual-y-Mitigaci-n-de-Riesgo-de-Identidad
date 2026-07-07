import { Box } from "@mui/material";
import EChartsReact from "echarts-for-react";
import { useEffect, useRef } from "react";


interface Props {
    /** Score de riesgo (0-100) */
    score: number;
    /** Etiqueta opcional */
    label?: string;
    /** Altura en píxeles */
    height?: number;
}


export default function RiskGauge({
    score,
    label,
    height = 300
}: Props) {

    const chartsRef = useRef<EChartsReact>(null);

    // Asegurar que el score esté dentro de rango
    const normalizedScore = Math.max(0, Math.min(100, score));

    // Determinar color basado en rango
    const getColor = (value: number): string => {
        if (value <= 33) return '#22c55e'; // Verde - Seguro
        if (value <= 66) return '#eab308'; // Amarillo - Medio
        return '#ef4444'; // Rojo - Crítico
    };

    const option = {
        series: [
            {
                type: 'gauge',
                center: ['50%', '60%'],
                startAngle: 200,
                endAngle: -20,
                min: 0,
                max: 100,
                splitNumber: 10,
                axisLine: {
                    lineStyle: {
                        width: 30,
                        color: [
                            [0.33, '#22c55e'],
                            [0.66, '#eab308'],
                            [1, '#ef4444']
                        ]
                    }
                },
                pointer: {
                    itemStyle: {
                        color: 'auto'
                    }
                },
                axisTick: {
                    distance: -30,
                    length: 8,
                    lineStyle: {
                        color: '#fff'
                    }
                },
                splitLine: {
                    distance: -30,
                    length: 30,
                    lineStyle: {
                        color: '#fff'
                    }
                },
                axisLabel: {
                    color: 'auto',
                    distance: 40,
                    fontSize: 12
                },
                detail: {
                    valueAnimation: true,
                    formatter: '{value}%',
                    color: getColor(normalizedScore),
                    fontSize: 32,
                    fontWeight: 'bold',
                    offsetCenter: [0, '-20%']
                },
                data: [{ value: normalizedScore, name: label || 'Risk Score' }]
            }
        ]
    };

    useEffect(() => {
        // Asegurar que la gráfica se redibuja cuando cambia el score
        if (chartsRef.current) {
            chartsRef.current.getEchartsInstance().setOption(option);
        }
    }, [normalizedScore, label]);

    return (
        <Box
            sx={{
                width: '100%',
                height: `${height}px`,
                display: 'flex',
                justifyContent: 'center'
            }}
        >
            <EChartsReact
                ref={chartsRef}
                option={option}
                style={{ width: '100%', height: '100%' }}
                opts={{ renderer: 'svg' }}
            />
        </Box>
    );
}
