/**
 * Tipos reutilizables para toda la aplicación
 */

/** Estados para StatusBadge y otros componentes de estado */
export type StatusType = "NORMAL" | "WARNING" | "CRITICAL";

/** Definición genérica de columna para DataTable */
export interface Column<T> {
  /** Identificador único de la columna */
  id: keyof T | string;
  /** Título visible en el header */
  label: string;
  /** Función para extraer/formatear el valor (opcional) */
  format?: (value: any) => React.ReactNode;
  /** Render completo de la fila para la columna (opcional) */
  render?: (item: T) => React.ReactNode;
  /** Ancho mínimo de la columna (opcional) */
  minWidth?: number | string;
  /** Alineación del contenido (opcional) */
  align?: "left" | "right" | "center";
}

/** Punto de dato genérico para gráficos */
export interface ChartDataPoint {
  /** Etiqueta del punto (ej: fecha, nombre) */
  label: string;
  /** Valor numérico */
  value: number;
  /** Metadata adicional opcional */
  metadata?: Record<string, unknown>;
}

/** Dato específico para gráficos de score de riesgo */
export interface RiskScoreData extends ChartDataPoint {
  /** Timestamp del dato */
  timestamp?: number | Date;
}

/** Respuesta genérica con estado de carga */
export interface LoadableState<T> {
  /** Datos cargados */
  data: T | null;
  /** Estado de carga */
  loading: boolean;
  /** Mensaje de error si existe */
  error: string | null;
}

/** Estado de paginación */
export interface PaginationState {
  /** Página actual (0-indexed) */
  page: number;
  /** Elementos por página */
  pageSize: number;
  /** Total de elementos */
  total: number;
}
