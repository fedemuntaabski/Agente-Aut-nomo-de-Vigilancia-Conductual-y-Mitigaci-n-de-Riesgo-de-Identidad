# 🚀 Guía de Inicio Rápido (Quick Start)

> **Tiempo estimado**: 10-15 minutos  
> **Prerequisitos**: Docker, Docker Compose, Git, Python 3.11+

## 1️⃣ Clonar y Configurar Proyecto

```bash
# Clonar repositorio
git clone <REPO_URL> ueba-system
cd ueba-system

# Crear rama de desarrollo
git checkout -b dev
```

## 2️⃣ Crear Cuenta Supabase y Obtener Credenciales

1. Ir a [supabase.com](https://supabase.com)
2. Crear nuevo proyecto (elige región más cercana)
3. Esperar a que se cree (⏰ ~2 minutos)
4. En el dashboard, ir a **Settings → API**
5. Copiar:
   - `Project URL` → Pegar en `SUPABASE_URL`
   - `anon public` → Pegar en `SUPABASE_ANON_KEY`
   - `service_role secret` → Pegar en `SUPABASE_SERVICE_KEY`

## 3️⃣ Configurar Variables de Entorno

```bash
# Copiar template
cp .env.example .env

# Editar .env con credenciales de Supabase
# Linux/Mac
nano .env

# Windows
notepad .env

# Completar en .env:
SUPABASE_URL=https://xxx.supabase.co
SUPABASE_ANON_KEY=eyJxxxx...
SUPABASE_SERVICE_KEY=eyJxxxx...
REDIS_HOST=localhost
REDIS_PORT=6379
ENVIRONMENT=dev
API_HOST=0.0.0.0
```

## 4️⃣ Crear Tablas en Supabase

**Opción A: Usar Script Python** (Recomendado)
```bash
# Configurar Python environment
make setup

# Ejecutar migración
python scripts/migrate_db.py
```

**Opción B: SQL Manual**
1. En Supabase dashboard → **SQL Editor**
2. Copiar contenido de `scripts/schema.sql`
3. Pegar y ejecutar

## 5️⃣ Levantar la Aplicación

```bash
# Con Docker Compose
make docker-build
make docker-up

# La API estará en: http://localhost:8000
# Swagger docs: http://localhost:8000/docs
# Redis estará en: localhost:6379

# Verificar health
curl http://localhost:8000/health
```

## 6️⃣ Ingestar Datos de Prueba

```bash
# En otra terminal, inyectar eventos LANL
python scripts/lanl_injector.py --file data/lanl/lanl_2_day1_1.gz --rate 100

# O enviar evento manual
curl -X POST http://localhost:8000/ingest/event \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": 1,
    "ip_address": "192.168.1.1",
    "hostname": "desktop-1",
    "process_name": "chrome.exe",
    "event_type": "PROCESS",
    "timestamp": "2024-01-01T12:00:00Z",
    "source_system": "lanl"
  }'
```

## ✅ Verificar que Funciona

```bash
# 1. Verificar salud
curl http://localhost:8000/health

# 2. Ver datos ingrestados en Supabase
# Dashboard: Tables → sessions → ver filas

# 3. Ver alertas generadas
# Dashboard: Tables → alerts → ver alertas

# 4. Ver logs de la API
make logs
```

## 📊 Próximos Pasos

1. **Ajustar parámetros UEBA**:
   - Editar `.env`: `SCORE_THRESHOLD_ALERT`, `ISOLATION_FOREST_CONTAMINATION`
   - Reiniciar: `make docker-up`

2. **Cargar dataset LANL completo**:
```bash
python scripts/lanl_injector.py --file data/lanl/lanl_2_day1_1.gz \
                                 --file data/lanl/lanl_2_day1_2.gz \
                                 --rate 1000
```

3. **Crear dashboard de alertas**:
   - Usar Supabase Realtime para actualizaciones en tiempo real
   - O usar Metabase/Grafana para visualizaciones

4. **Ejecutar tests**:
```bash
make test
```

## 🆘 Troubleshooting

### "Connection refused: redis"
```bash
# Verificar que Redis está corriendo
docker-compose ps

# Reiniciar servicios
make docker-down
make docker-up
```

### "Invalid Supabase credentials"
```bash
# Verificar .env tiene valores correctos
grep SUPABASE .env

# Prueba conexión manual
python -c "from app.config import supabase_client; print('✅ OK')"
```

### "Event ingestion failing"
```bash
# Ver logs de la API
make logs

# Verificar salud de servicios
curl http://localhost:8000/ready
```

### "Alerta no se creó"
- Verificar que score > `SCORE_THRESHOLD_ALERT` (default: 0.7)
- Aumentar contaminación del Isolation Forest en `.env`
- Ver histórico en `scoring_history` table en Supabase

## 📈 Estadísticas Típicas

Con dataset LANL (~10M eventos):
- **Tiempo de ingesta**: ~2-3 horas
- **Tablas principales**: sessions (10M filas), alerts (~1-5K filas)
- **Memory usage**: ~500MB (Redis) + API (200MB)
- **Disk usage**: ~2GB (PostgreSQL en Supabase, shared plan)

## 🔗 Recursos

- [FastAPI Docs](https://fastapi.tiangolo.com/)
- [Supabase Docs](https://supabase.com/docs)
- [Redis Docs](https://redis.io/docs/)
- [Scikit-learn Isolation Forest](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html)

## 📞 Soporte

Si encuentras problemas:
1. Revisar logs: `docker-compose logs -f api`
2. Abrir issue en GitHub
3. Contactar al equipo

---

**¡Listo para monitorear comportamiento!** 🎉
