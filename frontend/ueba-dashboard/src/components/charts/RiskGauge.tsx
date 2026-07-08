import { Box } from "@mui/material";
import EChartsReact from "echarts-for-react";
import { useEffect, useRef } from "react";
import { getScoreColor } from "../../utils/score";


interface Props {
    /** Trust score (0-100): HIGHER = safer, LOWER = riskier */
    score: number;
    /** Label shown below the score value */
    label?: string;
    /** Height in pixels */
    height?: number;
}


export default function RiskGauge({
    score,
    label,
    height = 300,
}: Props) {

    const chartsRef = useRef<EChartsReact>(null);
    const normalized = Math.max(0, Math.min(100, score));

    /**
     * Colour stops for trust score:
     *  0-33%  → red   (low trust = high risk)
     *  33-66% → amber (warning)
     *  66-100% → green (high trust = safe)
     */
    const option = {
        series: [
            {
                type: "gauge",
                center: ["50%", "60%"],
                startAngle: 200,
                endAngle: -20,
                min: 0,
                max: 100,
                splitNumber: 10,
                axisLine: {
                    lineStyle: {
                        width: 30,
                        color: [
                            [0.33, "#ef4444"],  // 0-33 → red (critical)
                            [0.66, "#eab308"],  // 33-66 → amber (warning)
                            [1,    "#22c55e"],  // 66-100 → green (safe)
                        ],
                    },
                },
                pointer: {
                    itemStyle: { color: "auto" },
                },
                axisTick: {
                    distance: -30,
                    length: 8,
                    lineStyle: { color: "#fff" },
                },
                splitLine: {
                    distance: -30,
                    length: 30,
                    lineStyle: { color: "#fff" },
                },
                axisLabel: {
                    color: "auto",
                    distance: 40,
                    fontSize: 11,
                },
                detail: {
                    valueAnimation: true,
                    formatter: "{value}",
                    color: getScoreColor(normalized),
                    fontSize: 36,
                    fontWeight: "bold",
                    offsetCenter: [0, "-15%"],
                },
                data: [{ value: normalized, name: label ?? "Trust Score" }],
            },
        ],
    };

    useEffect(() => {
        chartsRef.current?.getEchartsInstance().setOption(option);
    }, [normalized, label]);

    return (
        <Box sx={{ width: "100%", height: `${height}px`, display: "flex", justifyContent: "center" }}>
            <EChartsReact
                ref={chartsRef}
                option={option}
                style={{ width: "100%", height: "100%" }}
                opts={{ renderer: "svg" }}
            />
        </Box>
    );
}
