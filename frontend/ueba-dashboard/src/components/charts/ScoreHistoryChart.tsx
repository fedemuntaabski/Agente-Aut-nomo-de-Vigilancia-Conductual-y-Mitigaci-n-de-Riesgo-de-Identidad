import { Box } from "@mui/material";
import EChartsReact from "echarts-for-react";
import { useEffect, useRef } from "react";
import type { RiskScoreData } from "../../types";


interface Props {
    /** Array de datos históricos */
    data: RiskScoreData[];
    /** Altura en píxeles */
    height?: number;
    /** Mostrar puntos en la línea */
    showPoints?: boolean;
    /** Título de la serie (opcional) */
    seriesName?: string;
}


export default function ScoreHistoryChart({
    data,
    height = 300,
    showPoints = true,
    seriesName = 'Risk Score'
}: Props) {

    const chartsRef = useRef<EChartsReact>(null);

    // Preparar datos para la gráfica
    const labels = data.map(item => item.label);
    const values = data.map(item => item.value);

    const option = {
        tooltip: {
            trigger: 'axis',
            axisPointer: {
                type: 'shadow'
            }
        },
        grid: {
            left: '10%',
            right: '5%',
            top: '10%',
            bottom: '10%',
            containLabel: true
        },
        xAxis: {
            type: 'category',
            data: labels,
            axisLine: {
                lineStyle: {
                    color: 'rgba(255, 255, 255, 0.2)'
                }
            },
            axisLabel: {
                color: 'rgba(255, 255, 255, 0.7)',
                fontSize: 12
            }
        },
        yAxis: {
            type: 'value',
            min: 0,
            max: 100,
            axisLine: {
                lineStyle: {
                    color: 'rgba(255, 255, 255, 0.2)'
                }
            },
            splitLine: {
                lineStyle: {
                    color: 'rgba(255, 255, 255, 0.1)'
                }
            },
            axisLabel: {
                color: 'rgba(255, 255, 255, 0.7)',
                fontSize: 12
            }
        },
        series: [
            {
                name: seriesName,
                type: 'line',
                data: values,
                smooth: true,
                itemStyle: {
                    color: '#38bdf8'
                },
                lineStyle: {
                    color: '#38bdf8',
                    width: 2
                },
                areaStyle: {
                    color: 'rgba(56, 189, 248, 0.1)'
                },
                showSymbol: showPoints,
                symbol: 'circle',
                symbolSize: 6,
                emphasis: {
                    focus: 'series',
                    itemStyle: {
                        borderColor: '#38bdf8',
                        borderWidth: 2
                    }
                }
            }
        ]
    };

    useEffect(() => {
        // Redibujar cuando cambian los datos
        if (chartsRef.current) {
            chartsRef.current.getEchartsInstance().setOption(option);
        }
    }, [data, showPoints, seriesName]);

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
