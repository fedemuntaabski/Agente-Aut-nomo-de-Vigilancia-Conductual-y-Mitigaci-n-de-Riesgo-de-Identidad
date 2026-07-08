/**
 * Canonical mock data — single source of truth for ALL mock fetchers.
 *
 * Conventions:
 *  - User IDs: "u1" … "u10"
 *  - Alert IDs: "a1" … "a15"
 *  - Event IDs: "e<userId>-<seq>" (e.g. "e1-1")
 *  - Trust score: 0-100 (HIGHER = safer, LOWER = riskier)
 *    · ≤ 33 → CRITICAL
 *    · 34-65 → WARNING
 *    · ≥ 66 → NORMAL
 */

import type {
    UserRiskItem,
    UserDetailRecord,
    AlertItem,
    ScoreHistory,
    AgentEvent,
    DashboardSummaryMetric,
    AIModel,
    ModelVersion,
    RetrainingScheduleForm,
    ScoreSettingFormValues,
    RiskDistribution,
} from "../types/ueba";

// ─── Helpers ─────────────────────────────────────────────────────────────────

function isoDay(offsetDays: number): string {
    const d = new Date("2026-07-08T00:00:00Z");
    d.setDate(d.getDate() + offsetDays);
    return d.toISOString();
}

function weekHistory(
    mon: number, tue: number, wed: number, thu: number, fri: number, sat: number, sun: number
): ScoreHistory[] {
    const days = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
    const vals = [mon, tue, wed, thu, fri, sat, sun];
    return days.map((label, i) => ({
        label,
        value: vals[i],
        timestamp: isoDay(i - 7),
    }));
}

// ─── 1. Canonical user list (10 users) ───────────────────────────────────────

export const CANONICAL_USERS: UserRiskItem[] = [
    {
        id: "u1",
        name: "Carlos Gomez",
        username: "cgomez",
        email: "cgomez@empresa.com",
        department: "Operaciones",
        score: 21,
        status: "CRITICAL",
        lastActivity: "Hoy, 02:14",
        trend: "down",
        sparkline: [39, 35, 31, 28, 24, 22, 21],
    },
    {
        id: "u2",
        name: "Diego Ruiz",
        username: "druiz",
        email: "druiz@empresa.com",
        department: "Ventas",
        score: 28,
        status: "CRITICAL",
        lastActivity: "Hoy, 06:33",
        trend: "down",
        sparkline: [45, 41, 37, 34, 31, 29, 28],
    },
    {
        id: "u3",
        name: "Roberto Silva",
        username: "rsilva",
        email: "rsilva@empresa.com",
        department: "Legal",
        score: 45,
        status: "WARNING",
        lastActivity: "Hoy, 09:15",
        trend: "down",
        sparkline: [58, 55, 53, 50, 48, 47, 45],
    },
    {
        id: "u4",
        name: "Maria Lopez",
        username: "mlopez",
        email: "mlopez@empresa.com",
        department: "Finanzas",
        score: 52,
        status: "WARNING",
        lastActivity: "Hoy, 08:41",
        trend: "stable",
        sparkline: [55, 53, 52, 54, 51, 53, 52],
    },
    {
        id: "u5",
        name: "Miguel Castro",
        username: "mcastro",
        email: "mcastro@empresa.com",
        department: "Operaciones",
        score: 61,
        status: "WARNING",
        lastActivity: "Ayer, 16:45",
        trend: "up",
        sparkline: [50, 52, 54, 56, 58, 60, 61],
    },
    {
        id: "u6",
        name: "Ana Torres",
        username: "atorres",
        email: "atorres@empresa.com",
        department: "RRHH",
        score: 74,
        status: "NORMAL",
        lastActivity: "Ayer, 17:02",
        trend: "stable",
        sparkline: [73, 75, 74, 76, 73, 74, 74],
    },
    {
        id: "u7",
        name: "Elena Vega",
        username: "evega",
        email: "evega@empresa.com",
        department: "RRHH",
        score: 79,
        status: "NORMAL",
        lastActivity: "Hoy, 11:30",
        trend: "up",
        sparkline: [71, 73, 74, 76, 77, 78, 79],
    },
    {
        id: "u8",
        name: "Juan Perez",
        username: "jperez",
        email: "jperez@empresa.com",
        department: "TI",
        score: 85,
        status: "NORMAL",
        lastActivity: "Hoy, 10:21",
        trend: "stable",
        sparkline: [84, 85, 83, 86, 85, 84, 85],
    },
    {
        id: "u9",
        name: "Laura Mendez",
        username: "lmendez",
        email: "lmendez@empresa.com",
        department: "TI",
        score: 91,
        status: "NORMAL",
        lastActivity: "Hoy, 09:58",
        trend: "up",
        sparkline: [85, 86, 88, 89, 90, 90, 91],
    },
    {
        id: "u10",
        name: "Sofia Herrera",
        username: "sherrera",
        email: "sherrera@empresa.com",
        department: "Finanzas",
        score: 96,
        status: "NORMAL",
        lastActivity: "Hoy, 08:20",
        trend: "up",
        sparkline: [90, 91, 93, 94, 95, 95, 96],
    },
];

/** Top-at-risk users derived from canonical list (score ≤ 65, worst first) */
export const TOP_RISK_USERS: UserRiskItem[] = [...CANONICAL_USERS]
    .filter((u) => u.score <= 65)
    .sort((a, b) => a.score - b.score)
    .slice(0, 5);

// ─── 2. Canonical alert list ──────────────────────────────────────────────────

export const ALERT_ITEMS: AlertItem[] = [
    {
        id: "a1",
        userId: "u1",
        user: "Carlos Gomez",
        date: "2026-07-08 02:14",
        event: "Inicio de sesión fuera de horario habitual",
        severity: "Crítica",
        status: "Nueva",
        scoreAtTime: 21,
        actionTaken: undefined,
        details:
            "El usuario inició sesión a las 02:14 AM, fuera de su ventana habitual de 08:00-18:00. IP detectada en localización inusual.",
    },
    {
        id: "a2",
        userId: "u1",
        user: "Carlos Gomez",
        date: "2026-07-08 02:08",
        event: "Nueva ubicación de acceso detectada",
        severity: "Alta",
        status: "Investigando",
        scoreAtTime: 22,
        actionTaken: "Notificación enviada al equipo de seguridad",
        details: "IP 200.45.112.7 asociada a Mendoza, AR — no registrada en perfil del usuario.",
    },
    {
        id: "a3",
        userId: "u1",
        user: "Carlos Gomez",
        date: "2026-07-07 23:55",
        event: "Proceso no habitual ejecutado: net.exe",
        severity: "Alta",
        status: "Investigando",
        scoreAtTime: 24,
        actionTaken: "Proceso terminado remotamente",
        details: "net.exe ejecutado con flags de enumeración de red (/view, /domain).",
    },
    {
        id: "a4",
        userId: "u2",
        user: "Diego Ruiz",
        date: "2026-07-08 06:33",
        event: "Acceso a sistema CRM fuera de horario",
        severity: "Alta",
        status: "Nueva",
        scoreAtTime: 28,
        actionTaken: undefined,
        details: "Diego accedió al módulo de clientes estratégicos a las 06:33 AM sin solicitud previa.",
    },
    {
        id: "a5",
        userId: "u2",
        user: "Diego Ruiz",
        date: "2026-07-07 22:10",
        event: "Descarga masiva de registros de clientes",
        severity: "Crítica",
        status: "Investigando",
        scoreAtTime: 29,
        actionTaken: "Cuenta suspendida temporalmente",
        details: "Se descargaron 4 328 registros del CRM en una sola sesión. Volumen 45× mayor al promedio.",
    },
    {
        id: "a6",
        userId: "u3",
        user: "Roberto Silva",
        date: "2026-07-08 09:15",
        event: "Acceso a documentos legales confidenciales",
        severity: "Media",
        status: "Investigando",
        scoreAtTime: 45,
        actionTaken: "Solicitud de revisión manual enviada",
        details: "Acceso a carpeta /legal/contratos-m&a/ desde dispositivo no registrado.",
    },
    {
        id: "a7",
        userId: "u4",
        user: "Maria Lopez",
        date: "2026-07-08 08:41",
        event: "Nueva ubicación de acceso detectada",
        severity: "Media",
        status: "Investigando",
        scoreAtTime: 52,
        actionTaken: "Notificación enviada a supervisor",
        details: "Acceso desde aeropuerto EZE — ubicación no habitual pero plausible.",
    },
    {
        id: "a8",
        userId: "u4",
        user: "Maria Lopez",
        date: "2026-07-06 17:22",
        event: "Acceso a sistema SAP fuera de módulo habitual",
        severity: "Baja",
        status: "Resuelta",
        scoreAtTime: 53,
        actionTaken: "Confirmado como acceso legítimo por supervisor",
        details: "Módulo de RRHH en SAP — autorizado por proyecto trimestral.",
    },
    {
        id: "a9",
        userId: "u5",
        user: "Miguel Castro",
        date: "2026-07-07 16:45",
        event: "Autenticación fallida múltiple",
        severity: "Media",
        status: "Resuelta",
        scoreAtTime: 60,
        actionTaken: "Cambio de contraseña solicitado",
        details: "5 intentos fallidos en 3 minutos — probablemente olvido de contraseña.",
    },
    {
        id: "a10",
        userId: "u6",
        user: "Ana Torres",
        date: "2026-07-05 14:30",
        event: "Acceso inusual a expedientes de nómina",
        severity: "Baja",
        status: "Resuelta",
        scoreAtTime: 73,
        actionTaken: "Verificado — auditoría interna trimestral",
        details: "Acceso corresponde a ciclo de auditoría autorizado.",
    },
    {
        id: "a11",
        userId: "u3",
        user: "Roberto Silva",
        date: "2026-07-07 14:00",
        event: "USB externo conectado en equipo corporativo",
        severity: "Alta",
        status: "Nueva",
        scoreAtTime: 47,
        actionTaken: undefined,
        details: "Dispositivo USB Kingston 32 GB no corporativo conectado. Transferencia de archivos detectada.",
    },
    {
        id: "a12",
        userId: "u2",
        user: "Diego Ruiz",
        date: "2026-07-06 11:00",
        event: "Email con archivo adjunto externo a dominio",
        severity: "Media",
        status: "Resuelta",
        scoreAtTime: 31,
        actionTaken: "Email bloqueado por DLP",
        details: "Intento de envío de archivo Excel a cuenta personal gmail. Bloqueado por regla DLP.",
    },
    {
        id: "a13",
        userId: "u5",
        user: "Miguel Castro",
        date: "2026-07-06 08:00",
        event: "Inicio de sesión desde dispositivo no registrado",
        severity: "Media",
        status: "Resuelta",
        scoreAtTime: 58,
        actionTaken: "Dispositivo aprobado tras verificación",
        details: "Nuevo laptop personal (BYOD) — registrado tras aprobación del equipo de TI.",
    },
    {
        id: "a14",
        userId: "u1",
        user: "Carlos Gomez",
        date: "2026-07-07 22:30",
        event: "Acceso a directorio de RRHH sin permisos",
        severity: "Alta",
        status: "Investigando",
        scoreAtTime: 23,
        actionTaken: "Acceso revocado",
        details: "Intento de acceso a /rrhh/expedientes/ — directorio fuera de su perfil de permisos.",
    },
    {
        id: "a15",
        userId: "u2",
        user: "Diego Ruiz",
        date: "2026-07-05 20:00",
        event: "Conexión VPN desde país no habitual",
        severity: "Alta",
        status: "Investigando",
        scoreAtTime: 33,
        actionTaken: "Sesión terminada — pendiente de revisión",
        details: "VPN iniciada desde Brasil (GeoIP: São Paulo) — sin viaje registrado en RRHH.",
    },
];

// ─── 3. User detail records ───────────────────────────────────────────────────

/** Agent events per user */
const eventsU1: AgentEvent[] = [
    {
        id: "e1-1",
        timestamp: "2026-07-08T02:14:00Z",
        type: "login",
        description: "Inicio de sesión fuera del horario habitual (02:14 AM)",
        impact: -12,
        device: "Dell Latitude 7440",
        location: "Mendoza, AR",
    },
    {
        id: "e1-2",
        timestamp: "2026-07-08T02:08:00Z",
        type: "location",
        description: "Nueva ubicación detectada: IP 200.45.112.7 (Mendoza, AR)",
        impact: -9,
        device: "Dell Latitude 7440",
        location: "Mendoza, AR",
    },
    {
        id: "e1-3",
        timestamp: "2026-07-07T23:55:00Z",
        type: "process",
        description: "Proceso no habitual: net.exe con flags de enumeración (/view /domain)",
        impact: -7,
        device: "Dell Latitude 7440",
    },
    {
        id: "e1-4",
        timestamp: "2026-07-07T22:30:00Z",
        type: "file_access",
        description: "Acceso a directorio /rrhh/expedientes/ sin permisos habituales",
        impact: -5,
        device: "Dell Latitude 7440",
    },
    {
        id: "e1-5",
        timestamp: "2026-07-07T18:00:00Z",
        type: "login",
        description: "Inicio de sesión normal al final de jornada",
        impact: 0,
        device: "Dell Latitude 7440",
        location: "Buenos Aires, AR",
    },
];

const eventsU2: AgentEvent[] = [
    {
        id: "e2-1",
        timestamp: "2026-07-08T06:33:00Z",
        type: "login",
        description: "Acceso al CRM fuera de horario (06:33 AM)",
        impact: -8,
        device: "ThinkPad X1",
        location: "Buenos Aires, AR",
    },
    {
        id: "e2-2",
        timestamp: "2026-07-07T22:10:00Z",
        type: "file_access",
        description: "Descarga masiva: 4 328 registros de clientes exportados",
        impact: -15,
        device: "ThinkPad X1",
    },
    {
        id: "e2-3",
        timestamp: "2026-07-06T11:00:00Z",
        type: "network",
        description: "Intento de envío de archivo a cuenta personal (bloqueado por DLP)",
        impact: -10,
        device: "ThinkPad X1",
    },
    {
        id: "e2-4",
        timestamp: "2026-07-05T20:00:00Z",
        type: "location",
        description: "VPN iniciada desde Brasil (São Paulo) — país no habitual",
        impact: -12,
        location: "São Paulo, BR",
    },
];

const eventsU3: AgentEvent[] = [
    {
        id: "e3-1",
        timestamp: "2026-07-08T09:15:00Z",
        type: "file_access",
        description: "Acceso a /legal/contratos-m&a/ desde dispositivo no registrado",
        impact: -7,
        device: "MacBook Pro (personal)",
    },
    {
        id: "e3-2",
        timestamp: "2026-07-07T14:00:00Z",
        type: "usb",
        description: "USB Kingston 32 GB no corporativo conectado — transferencia detectada",
        impact: -12,
        device: "Dell Latitude 5540",
    },
    {
        id: "e3-3",
        timestamp: "2026-07-06T16:00:00Z",
        type: "login",
        description: "Inicio de sesión habitual",
        impact: 0,
        device: "Dell Latitude 5540",
        location: "Buenos Aires, AR",
    },
];

const eventsU4: AgentEvent[] = [
    {
        id: "e4-1",
        timestamp: "2026-07-08T08:41:00Z",
        type: "location",
        description: "Nueva ubicación: aeropuerto EZE — fuera del perfil habitual",
        impact: -6,
        location: "Ezeiza, AR",
    },
    {
        id: "e4-2",
        timestamp: "2026-07-06T17:22:00Z",
        type: "file_access",
        description: "Acceso a módulo RRHH en SAP (fuera de sus módulos habituales)",
        impact: -3,
        device: "MacBook Pro 14",
    },
    {
        id: "e4-3",
        timestamp: "2026-07-06T09:00:00Z",
        type: "login",
        description: "Inicio de sesión normal",
        impact: 0,
        device: "MacBook Pro 14",
        location: "Buenos Aires, AR",
    },
];

const eventsU5: AgentEvent[] = [
    {
        id: "e5-1",
        timestamp: "2026-07-07T16:45:00Z",
        type: "auth_fail",
        description: "5 intentos fallidos de autenticación en 3 minutos",
        impact: -5,
        device: "Laptop personal (BYOD)",
    },
    {
        id: "e5-2",
        timestamp: "2026-07-06T08:00:00Z",
        type: "login",
        description: "Inicio de sesión desde dispositivo no registrado (BYOD)",
        impact: -3,
        device: "Laptop personal (BYOD)",
        location: "Buenos Aires, AR",
    },
    {
        id: "e5-3",
        timestamp: "2026-07-05T09:00:00Z",
        type: "login",
        description: "Inicio de sesión habitual",
        impact: 0,
        device: "HP EliteBook 840",
        location: "Buenos Aires, AR",
    },
];

/** Alert subsets per user (derived from ALERT_ITEMS) */
const alertsU1 = ALERT_ITEMS.filter((a) => a.userId === "u1");
const alertsU2 = ALERT_ITEMS.filter((a) => a.userId === "u2");
const alertsU3 = ALERT_ITEMS.filter((a) => a.userId === "u3");
const alertsU4 = ALERT_ITEMS.filter((a) => a.userId === "u4");
const alertsU5 = ALERT_ITEMS.filter((a) => a.userId === "u5");

export const USER_DETAIL_RECORDS: UserDetailRecord[] = [
    {
        id: "u1",
        name: "Carlos Gomez",
        username: "cgomez",
        email: "cgomez@empresa.com",
        role: "Analista de Operaciones",
        primaryDevice: "Dell Latitude 7440",
        lastConnection: "2026-07-08 02:14",
        department: "Operaciones",
        score: 21,
        status: "CRITICAL",
        trend: "down",
        history: weekHistory(39, 35, 31, 28, 24, 22, 21),
        recentEvents: eventsU1,
        alertHistory: alertsU1,
        scoreExplanation: [
            "Inicio de sesión a las 02:14 AM (patrón habitual: 08:00-18:00)",
            "Nueva ubicación: Mendoza — no registrada en perfil",
            "Ejecución de net.exe con flags de enumeración de red",
            "Acceso a /rrhh/expedientes/ sin permisos configurados",
            "Tendencia de score en descenso durante 7 días consecutivos",
        ],
    },
    {
        id: "u2",
        name: "Diego Ruiz",
        username: "druiz",
        email: "druiz@empresa.com",
        role: "Ejecutivo de Ventas Senior",
        primaryDevice: "ThinkPad X1 Carbon",
        lastConnection: "2026-07-08 06:33",
        department: "Ventas",
        score: 28,
        status: "CRITICAL",
        trend: "down",
        history: weekHistory(45, 41, 37, 34, 31, 29, 28),
        recentEvents: eventsU2,
        alertHistory: alertsU2,
        scoreExplanation: [
            "Descarga masiva de 4 328 registros de clientes (45× el volumen promedio)",
            "Acceso desde Brasil vía VPN — país no registrado en perfil",
            "Intento de exfiltración bloqueado por DLP",
            "Acceso al CRM fuera de horario habitual",
        ],
    },
    {
        id: "u3",
        name: "Roberto Silva",
        username: "rsilva",
        email: "rsilva@empresa.com",
        role: "Abogado Senior",
        primaryDevice: "Dell Latitude 5540",
        lastConnection: "2026-07-08 09:15",
        department: "Legal",
        score: 45,
        status: "WARNING",
        trend: "down",
        history: weekHistory(58, 55, 53, 50, 48, 47, 45),
        recentEvents: eventsU3,
        alertHistory: alertsU3,
        scoreExplanation: [
            "USB no corporativo conectado con transferencia de datos",
            "Acceso a documentos M&A confidenciales desde dispositivo personal",
            "Score en leve descenso durante la semana",
        ],
    },
    {
        id: "u4",
        name: "Maria Lopez",
        username: "mlopez",
        email: "mlopez@empresa.com",
        role: "Analista Financiero",
        primaryDevice: "MacBook Pro 14",
        lastConnection: "2026-07-08 08:41",
        department: "Finanzas",
        score: 52,
        status: "WARNING",
        trend: "stable",
        history: weekHistory(55, 53, 52, 54, 51, 53, 52),
        recentEvents: eventsU4,
        alertHistory: alertsU4,
        scoreExplanation: [
            "Nueva ubicación: aeropuerto EZE — fuera del patrón habitual",
            "Acceso a módulo RRHH de SAP fuera de sus permisos habituales",
        ],
    },
    {
        id: "u5",
        name: "Miguel Castro",
        username: "mcastro",
        email: "mcastro@empresa.com",
        role: "Supervisor de Operaciones",
        primaryDevice: "HP EliteBook 840",
        lastConnection: "2026-07-07 16:45",
        department: "Operaciones",
        score: 61,
        status: "WARNING",
        trend: "up",
        history: weekHistory(50, 52, 54, 56, 58, 60, 61),
        recentEvents: eventsU5,
        alertHistory: alertsU5,
        scoreExplanation: [
            "Múltiples intentos fallidos de autenticación (posible olvido de contraseña)",
            "Inicio de sesión desde dispositivo BYOD no previamente registrado",
        ],
    },
    {
        id: "u6",
        name: "Ana Torres",
        username: "atorres",
        email: "atorres@empresa.com",
        role: "Analista de RRHH",
        primaryDevice: "Dell Latitude 5540",
        lastConnection: "2026-07-07 17:02",
        department: "RRHH",
        score: 74,
        status: "NORMAL",
        trend: "stable",
        history: weekHistory(73, 75, 74, 76, 73, 74, 74),
        recentEvents: [],
        alertHistory: ALERT_ITEMS.filter((a) => a.userId === "u6"),
        scoreExplanation: [],
    },
    {
        id: "u7",
        name: "Elena Vega",
        username: "evega",
        email: "evega@empresa.com",
        role: "Especialista en Compensaciones",
        primaryDevice: "MacBook Air M2",
        lastConnection: "2026-07-08 11:30",
        department: "RRHH",
        score: 79,
        status: "NORMAL",
        trend: "up",
        history: weekHistory(71, 73, 74, 76, 77, 78, 79),
        recentEvents: [],
        alertHistory: [],
        scoreExplanation: [],
    },
    {
        id: "u8",
        name: "Juan Perez",
        username: "jperez",
        email: "jperez@empresa.com",
        role: "Ingeniero de Sistemas",
        primaryDevice: "MacBook Pro 16",
        lastConnection: "2026-07-08 10:21",
        department: "TI",
        score: 85,
        status: "NORMAL",
        trend: "stable",
        history: weekHistory(84, 85, 83, 86, 85, 84, 85),
        recentEvents: [],
        alertHistory: [],
        scoreExplanation: [],
    },
    {
        id: "u9",
        name: "Laura Mendez",
        username: "lmendez",
        email: "lmendez@empresa.com",
        role: "Arquitecta de Soluciones",
        primaryDevice: "MacBook Pro 14",
        lastConnection: "2026-07-08 09:58",
        department: "TI",
        score: 91,
        status: "NORMAL",
        trend: "up",
        history: weekHistory(85, 86, 88, 89, 90, 90, 91),
        recentEvents: [],
        alertHistory: [],
        scoreExplanation: [],
    },
    {
        id: "u10",
        name: "Sofia Herrera",
        username: "sherrera",
        email: "sherrera@empresa.com",
        role: "Directora de Finanzas",
        primaryDevice: "MacBook Pro 16",
        lastConnection: "2026-07-08 08:20",
        department: "Finanzas",
        score: 96,
        status: "NORMAL",
        trend: "up",
        history: weekHistory(90, 91, 93, 94, 95, 95, 96),
        recentEvents: [],
        alertHistory: [],
        scoreExplanation: [],
    },
];

// ─── 4. Dashboard summary ─────────────────────────────────────────────────────

export const DASHBOARD_METRICS: DashboardSummaryMetric[] = [
    {
        id: "total_users",
        label: "Usuarios monitoreados",
        value: "245",
        description: "Cuentas activas supervisadas por el motor UEBA",
        trend: { value: "+12 este mes", positive: true },
    },
    {
        id: "critical_users",
        label: "Usuarios en riesgo crítico",
        value: "2",
        description: "Usuarios con score ≤ 33 que requieren acción inmediata",
        trend: { value: "+1 vs ayer", positive: false },
    },
    {
        id: "active_alerts",
        label: "Alertas activas",
        value: "8",
        description: "Alertas nuevas o en investigación",
        trend: { value: "+3 hoy", positive: false },
    },
    {
        id: "avg_score",
        label: "Score promedio global",
        value: "62",
        description: "Promedio de confianza sobre el total de usuarios",
        trend: { value: "-4 esta semana", positive: false },
    },
];

export const ORG_RISK_HISTORY = [
    { label: "Lun", value: 71 },
    { label: "Mar", value: 68 },
    { label: "Mié", value: 70 },
    { label: "Jue", value: 65 },
    { label: "Vie", value: 63 },
    { label: "Sáb", value: 64 },
    { label: "Dom", value: 62 },
];

export const RISK_DISTRIBUTION: RiskDistribution = {
    normal: 7,
    warning: 3,
    critical: 2,   // (using 10-user sample)
};

// ─── 5. AI Model ──────────────────────────────────────────────────────────────

export const AI_MODEL: AIModel = {
    id: "model-v3",
    version: "3.2.1",
    algorithm: "Isolation Forest + reglas UEBA",
    lastRetrain: "2026-07-05 03:20",
    nextRetrain: "2026-07-12 03:20",
    accuracy: 94.3,
    falsePositiveRate: 3.8,
    trainingEvents: "1.2M eventos",
    status: "active",
};

export const MODEL_VERSIONS: ModelVersion[] = [
    { version: "3.2.1", date: "2026-07-05", accuracy: 94.3, falsePositiveRate: 3.8, trainingEvents: "1.2M" },
    { version: "3.2.0", date: "2026-06-28", accuracy: 93.1, falsePositiveRate: 4.2, trainingEvents: "1.1M" },
    { version: "3.1.2", date: "2026-06-21", accuracy: 92.5, falsePositiveRate: 4.7, trainingEvents: "1.0M" },
    { version: "3.1.1", date: "2026-06-14", accuracy: 91.8, falsePositiveRate: 5.1, trainingEvents: "950K" },
    { version: "3.1.0", date: "2026-06-07", accuracy: 90.2, falsePositiveRate: 5.8, trainingEvents: "900K" },
    { version: "3.0.0", date: "2026-05-31", accuracy: 88.9, falsePositiveRate: 6.3, trainingEvents: "850K" },
];

export const DEFAULT_RETRAINING_SCHEDULE: RetrainingScheduleForm = {
    frequency: "weekly",
    hour: 3,
    timeWindowDays: 30,
    enabled: true,
};

export const DEFAULT_SCORE_SETTINGS: ScoreSettingFormValues = {
    criticalMax: 33,
    warningMax: 65,
    actions: {
        onWarning: { alert: true, notify: true, restrict: false },
        onCritical: { alert: true, notify: true, restrict: true, block: false },
    },
};