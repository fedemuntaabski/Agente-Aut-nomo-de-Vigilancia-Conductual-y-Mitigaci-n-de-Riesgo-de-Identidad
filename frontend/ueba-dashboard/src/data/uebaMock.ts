import type {
    AlertItem,
    DashboardSummaryMetric,
    ModelMetricItem,
    ScoreSettingFormValues,
    UserDetailRecord,
    UserRiskItem
} from "../types/ueba";

export const dashboardSummaryMetrics: DashboardSummaryMetric[] = [
    {
        label: "Usuarios monitoreados",
        value: "245",
        description: "Cuentas activas supervisadas por el motor UEBA"
    },
    {
        label: "Usuarios en riesgo",
        value: "8",
        description: "Usuarios con comportamiento fuera de lo esperado"
    },
    {
        label: "Alertas activas",
        value: "12",
        description: "Alertas nuevas o en investigación"
    },
    {
        label: "Score promedio global",
        value: "87",
        description: "Promedio actual de riesgo sobre el total de usuarios"
    }
];

export const topRiskUsers: UserRiskItem[] = [
    {
        id: "1",
        name: "Carlos Gomez",
        username: "cgomez",
        department: "Operaciones",
        score: 21,
        status: "CRITICAL",
        lastActivity: "Hoy, 02:14"
    },
    {
        id: "2",
        name: "Maria Lopez",
        username: "mlopez",
        department: "Finanzas",
        score: 48,
        status: "WARNING",
        lastActivity: "Hoy, 08:41"
    },
    {
        id: "3",
        name: "Juan Perez",
        username: "jperez",
        department: "TI",
        score: 62,
        status: "WARNING",
        lastActivity: "Ayer, 19:30"
    }
];

export const riskHistory = [
    { label: "Lun", value: 78 },
    { label: "Mar", value: 81 },
    { label: "Mié", value: 83 },
    { label: "Jue", value: 79 },
    { label: "Vie", value: 87 },
    { label: "Sáb", value: 90 },
    { label: "Dom", value: 87 }
];

export const usersTableData: UserRiskItem[] = [
    {
        id: "1",
        name: "Juan Perez",
        username: "jperez",
        department: "TI",
        score: 92,
        status: "NORMAL",
        lastActivity: "Hoy, 10:21"
    },
    {
        id: "2",
        name: "Maria Lopez",
        username: "mlopez",
        department: "Finanzas",
        score: 48,
        status: "WARNING",
        lastActivity: "Hoy, 08:41"
    },
    {
        id: "3",
        name: "Carlos Gomez",
        username: "cgomez",
        department: "Operaciones",
        score: 21,
        status: "CRITICAL",
        lastActivity: "Hoy, 02:14"
    },
    {
        id: "4",
        name: "Ana Torres",
        username: "atorres",
        department: "RRHH",
        score: 76,
        status: "NORMAL",
        lastActivity: "Ayer, 17:02"
    }
];

export const alertItems: AlertItem[] = [
    {
        id: "a1",
        user: "Carlos Gomez",
        date: "2026-07-07 02:14",
        event: "Inicio de sesión fuera de horario",
        severity: "Crítica",
        status: "Nueva"
    },
    {
        id: "a2",
        user: "Maria Lopez",
        date: "2026-07-07 08:41",
        event: "Nueva ubicación detectada",
        severity: "Alta",
        status: "Investigando"
    },
    {
        id: "a3",
        user: "Juan Perez",
        date: "2026-07-06 19:30",
        event: "Proceso no habitual ejecutado",
        severity: "Media",
        status: "Resuelta"
    }
];

export const modelMetrics: ModelMetricItem[] = [
    {
        label: "Algoritmo utilizado",
        value: "Isolation Forest + reglas UEBA",
        description: "Modelo híbrido para detectar anomalías y priorizar alertas"
    },
    {
        label: "Último entrenamiento",
        value: "2026-07-05 03:20",
        description: "Última reentrenamiento programado con nuevos eventos"
    },
    {
        label: "Datos usados",
        value: "1.2M eventos",
        description: "Eventos autenticación, proceso y ubicación"
    },
    {
        label: "Precisión",
        value: "94.3%",
        description: "Precisión medida sobre el conjunto de validación"
    },
    {
        label: "Falsos positivos",
        value: "3.8%",
        description: "Tasa actual de alertas a revisar manualmente"
    }
];

export const defaultScoreSettings: ScoreSettingFormValues = {
    alertThreshold: 70,
    criticalThreshold: 85,
    lowScoreActions: {
        alert: true,
        block: false,
        mfa: true
    }
};

export const userDetailRecords: UserDetailRecord[] = [
    {
        id: "1",
        name: "Carlos Gomez",
        username: "cgomez",
        role: "Analista de operaciones",
        primaryDevice: "Dell Latitude 7440",
        lastConnection: "2026-07-07 02:14",
        department: "Operaciones",
        score: 21,
        status: "CRITICAL",
        history: [
            { label: "Lun", value: 39 },
            { label: "Mar", value: 35 },
            { label: "Mié", value: 31 },
            { label: "Jue", value: 28 },
            { label: "Vie", value: 24 },
            { label: "Sáb", value: 22 },
            { label: "Dom", value: 21 }
        ],
        recentEvents: [
            {
                date: "2026-07-07 02:14",
                event: "Inicio fuera de horario habitual",
                impact: "+12"
            },
            {
                date: "2026-07-07 02:08",
                event: "Nueva ubicación detectada",
                impact: "+9"
            },
            {
                date: "2026-07-06 23:55",
                event: "Nuevo proceso ejecutado",
                impact: "+7"
            }
        ],
        scoreExplanation: [
            "Inicio fuera de horario habitual",
            "Nueva ubicación",
            "Nuevo proceso ejecutado"
        ]
    },
    {
        id: "2",
        name: "Maria Lopez",
        username: "mlopez",
        role: "Analista financiero",
        primaryDevice: "MacBook Pro 14",
        lastConnection: "2026-07-07 08:41",
        department: "Finanzas",
        score: 48,
        status: "WARNING",
        history: [
            { label: "Lun", value: 62 },
            { label: "Mar", value: 58 },
            { label: "Mié", value: 55 },
            { label: "Jue", value: 51 },
            { label: "Vie", value: 49 },
            { label: "Sáb", value: 47 },
            { label: "Dom", value: 48 }
        ],
        recentEvents: [
            {
                date: "2026-07-07 08:41",
                event: "Nueva ubicación detectada",
                impact: "+8"
            },
            {
                date: "2026-07-06 17:22",
                event: "Acceso a sistema sensible",
                impact: "+5"
            }
        ],
        scoreExplanation: [
            "Nueva ubicación",
            "Acceso a sistema sensible",
            "Variación en patrón de horario"
        ]
    }
];