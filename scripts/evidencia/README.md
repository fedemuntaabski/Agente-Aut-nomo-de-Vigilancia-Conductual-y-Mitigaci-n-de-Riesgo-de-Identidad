# Evidencia

Scripts de medición y verificación que respaldan cifras de la memoria. No forman parte del pipeline productivo ni los usa la API. Se corren desde la raíz del repositorio; la mayoría necesita el paquete de dataset (`data/feature/`, `data/processed/`, `scripts/models/`).

| Archivo | Qué mide o verifica |
|---|---|
| `bench_rnf01_latencia.py` → `bench_rnf01_resultado.json` | RNF-01: latencia de `POST /eventos` en local |
| `bench_rnf02_agente.py` → `rnf02_agente.csv` | RNF-02: CPU, memoria e hilos del agente |
| `bench_aws_latencia.py` → `bench_aws_resultado.json` | Latencia de `POST /eventos` contra la API en AWS |
| `bench_componentes_aws.py` → `bench_componentes_aws_{ec2,pc}.json` | Ida y vuelta a Redis (Upstash) y Postgres (Supabase) desde la EC2 y desde la PC |
| `contar_viajes_process_event.py` | Viajes a Redis por evento |
| `verificar_decaimiento.py` | Decaimiento temporal de punta a punta |
| `gap_5a_replay.py` | Dilución de `regla_piso` entre el día intermedio y el cierre |
| `lstm_chunk1_timing.py` | Tiempo real hasta cerrar el primer chunk LSTM |
| `ablacion_features_isoforest.py` | Si alguna feature domina IsolationForest |
| `ablacion_orden_lstm.py` | Si el orden de los 50 pasos importa al LSTM |
| `verificacion_demo_vpn_country_changed.py` | Dependencia de la demo VPN de `country_changed` |
| `auditoria_fuga_scaler_iso.py`, `auditoria_fuga_scaler_lstm.py` | Fuga de información por los scalers ajustados con test |
| `auditoria_tz_utc_vienna.py` | Efecto de calcular horas en UTC contra Europe/Vienna |
| `metricas_sin_etiquetas.py` | Métricas sin etiquetas de IsolationForest, LSTM y score híbrido |
| `tercer_modelo.py`, `markov_dev.py` | Selección del tercer modelo y camino Markov en CLUE DEV |
| `replay_equivalencia_v1.py` | Equivalencia de scoring entre dos versiones de `api/` (prueba A/B) |
| `e2e_sandbox.sh`, `post_e2e.sh`, `medir_ram.py` | Pipeline Fase1-6 de punta a punta en sandbox, gate y RAM |
| `tiempos_lstm_cpu_gpu.py`, `comparar_cpu_gpu.py` | Tiempos y paridad CPU/GPU del LSTM |
