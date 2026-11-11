"""Ficha Markdown por caso para el etiquetado ciego de CLUE DEV (docs/revision_modelos_20261028/76_, 11j_).

Lee casos.csv (caso_id, usuario, fecha) y mapa_uid.csv de --dir y los eventos reales de
data/processed/clean_valid_*.parquet. No lee scores ni la clave. Dia = dia UTC, como lo puntua el modelo;
las horas se muestran en Europe/Vienna.

    python scripts/etiquetado/fichas.py --dir data/sandbox/20261111/etiquetado --casos piloto.csv --salida fichas_piloto
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import pandas as pd

RAIZ = Path(__file__).resolve().parents[2]
# 3 de los 63 usuarios DEV son low_activity (menos de 20 eventos en todo CLUE): sus eventos estan en el otro archivo
EVENTOS = [(RAIZ / f"data/processed/clean_{c}_*.parquet").as_posix() for c in ("valid", "low_activity")]
TZ = "Europe/Vienna"
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
ESCRITURA = ["file_written", "file_created", "file_updated"]
BORRADO = ["file_deleted", "deleted_from_trashbin"]
ADMIN = ["user_added_to_group", "user_created", "user_removed_from_group", "quota_changed", "user_became_groupadmin",
         "group_created", "user_deleted", "password_changed", "app_enabled", "email_changed", "app_disabled",
         "fullname_changed", "groupadmin_removed_from_group", "group_deleted"]
# Se resumen por carpeta en vez de listarse uno por uno: pueden ser miles.
MASIVOS = BORRADO + ["file_renamed", "file_copied", "restored_from_trashbin", "version_restored",
                     "admin_settings_changed", "user_data_viewed"]
RUTINA = ["file_accessed", *ESCRITURA, "login_attempt", "login_successful", "login_failed", "logout_occured"]
# identificadores internos o repetidos de otro campo: no dicen nada al revisor
OCULTAS = {"token", "id", "fileSource", "itemSource", "itemTarget", "deletedShares", "uidOwner"}
PROHIBIDAS = ("score", "nivel", "hibrido", "risk_", "alerta", "estrato", "novedad")


def cargar(d: Path, uids: list[str]) -> pd.DataFrame:
    cache = d / "eventos_dev.parquet"
    if not cache.exists():
        duckdb.connect().execute(
            f"""copy (
                select id, time, uid, type, role, location_country as pais,
                       coalesce(p->>'$.path', p->>'$.newpath', p->>'$.filePath', p->>'$.fileTarget') as path,
                       p->>'$.user' as p_user, p->>'$.ip' as ip,
                       case when type in ('file_accessed','file_written','file_created','file_updated','file_deleted',
                                          'login_attempt','login_successful','login_failed','logout_occured')
                            then null else params_json end as params
                from (select *, params_json::json as p from read_parquet({EVENTOS}, union_by_name=true))
                where uid in (select unnest(?))
                order by uid, id) to '{cache.as_posix()}' (format parquet)""", [uids])
    ev = pd.read_parquet(cache)
    assert set(uids) <= set(ev["uid"]), "usuarios del mapa sin eventos"
    return ev


def corto(path) -> str:
    """Cada tramo a sus 3 primeras palabras (la cuarta es una profesion al azar); rutas largas, sin el medio."""
    if not isinstance(path, str) or not path.strip("/"):
        return "(sin ruta)" if not isinstance(path, str) else "/"
    t = ["-".join(x.split("-")[:3]) for x in path.strip("/").split("/")]
    if len(t) > 4:
        t = t[:2] + [f"…{len(t) - 3}…"] + t[-1:]
    return "/" + "/".join(t)


def preparar(u: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Columnas derivadas por evento y la tabla diaria de un usuario."""
    u = u.sort_values("id").reset_index(drop=True)
    u["fecha"] = u["time"].dt.strftime("%Y-%m-%d")
    loc = u["time"].dt.tz_convert(TZ)
    u["hora"], u["hms"], u["minuto"] = loc.dt.hour, loc.dt.strftime("%H:%M:%S"), u["time"].dt.floor("min")
    tramos = u["path"].str.strip("/").str.split("/")
    u["raiz"] = tramos.str[0]
    u["carpeta"] = tramos.str[:2].str.join("/")  # raiz + un tramo: donde trabaja
    u["dir"] = u["path"].str.rsplit("/", n=1).str[0]
    for c in ("path", "raiz", "carpeta", "dir"):
        u[c + "_nueva"] = u[c].notna() & (u.groupby(c)["fecha"].transform("min") == u["fecha"])
    es = lambda tipos: u["type"].isin(tipos)  # noqa: E731
    f = pd.DataFrame({
        "fecha": u["fecha"], "lecturas": u["type"] == "file_accessed", "escrituras": es(ESCRITURA),
        "borrados": es(BORRADO), "compartir": u["type"].str.contains("share") | (u["type"] == "permission_changed"),
        "admin": es(ADMIN), "fallos_login": u["type"] == "login_failed", "fuera_7_20": (u["hora"] < 7) | (u["hora"] >= 20)})
    dias = f.groupby("fecha").sum().astype(int)
    g = u.groupby("fecha")
    dias.insert(0, "eventos", g.size())
    dias["rutas"], dias["directorios"], dias["raices"] = g["path"].nunique(), g["dir"].nunique(), g["raiz"].nunique()
    dias["rutas_nuevas"] = u[u["path_nueva"]].groupby("fecha")["path"].nunique()
    dias["raices_nuevas"] = u[u["raiz_nueva"]].groupby("fecha")["raiz"].nunique()
    dias["minutos_activos"] = g["minuto"].nunique()
    dias["max_por_minuto"] = u.groupby(["fecha", "minuto"]).size().groupby("fecha").max()
    return u, dias.fillna(0).astype(int)


def pct(s: pd.Series, n: int = 8, minimo: float = 1.0, fmt=str) -> str:
    p = (s.value_counts(normalize=True) * 100)
    p = p[p >= minimo].head(n)
    return " · ".join(f"{fmt(k)} {v:.0f}" for k, v in p.items()) or "—"


def cuenta(s: pd.Series, n: int = 10, fmt=str) -> str:
    c = s.value_counts()
    return " · ".join(f"{fmt(k)} {v}" for k, v in c.head(n).items()) + (f" · (+{len(c) - n} más)" if len(c) > n else "")


def marcar(d: pd.DataFrame, col: str, valor) -> str:
    nueva = bool(d.loc[d[col] == valor, col + "_nueva"].any())
    return corto("/" + valor if col != "path" and not str(valor).startswith("/") else valor) + ("*" if nueva else "")


def detalle(params) -> str:
    try:
        p = json.loads(params) if params else {}
    except ValueError:
        return str(params)[:120]
    if isinstance(p.get("expiration"), dict):
        p["expiration"] = str(p["expiration"].get("date", ""))[:10]
    return " ".join(f"{k}={corto(v) if isinstance(v, str) and v.startswith('/') else str(v)[:60]}"
                    for k, v in p.items() if k not in OCULTAS)


def rachas(d: pd.DataFrame) -> list[str]:
    corte = (d["type"] != d["type"].shift()) | (d["dir"].fillna("") != d["dir"].fillna("").shift()) \
        | (d["time"].diff().dt.total_seconds() > 900)
    out = []
    for _, r in d.groupby(corte.cumsum()):
        donde = marcar(r, "dir", r["dir"].iloc[0]) if isinstance(r["dir"].iloc[0], str) else ""
        rutas = f" ({r['path'].nunique()} rutas)" if r["path"].nunique() > 1 else ""
        fin = f"–{r['hms'].iloc[-1]}" if len(r) > 1 else " " * 9
        ritmo = f" (uno cada ~{r['time'].diff().dt.total_seconds().median():.0f} s)" if len(r) >= 5 else ""
        out.append((len(r), f"{r['hms'].iloc[0]}{fin}  {r['type'].iloc[0]} ×{len(r)}{ritmo}  {donde}{rutas}"))
    return out


def ficha(caso: str, usuario: str, fecha: str, u: pd.DataFrame, dias: pd.DataFrame) -> str:
    d = u[u["fecha"] == fecha]
    assert len(d), f"{caso}: sin eventos el {fecha}"
    h, prev = u[u["fecha"] < fecha], dias[dias.index < fecha]
    base, hoy = prev.tail(30), dias.loc[fecha]
    dia_sem = pd.Timestamp(fecha).dayofweek
    L = [f"# {caso} · {usuario} · {fecha} ({DIAS[dia_sem]})", "",
         "Día UTC; horas en hora de Viena. Rutas abreviadas (3 palabras por tramo, `…n…` = tramos omitidos). "
         "`*` = nunca visto antes en la historia de este usuario.", "", "## Historia previa"]
    if len(prev):
        ult8 = prev[prev.index >= (pd.Timestamp(fecha) - pd.Timedelta(weeks=8)).strftime("%Y-%m-%d")]
        L += [f"- Primer evento {prev.index[0]}. Días activos previos: {len(prev)} "
              f"(últimas 8 semanas: {len(ult8) / 8:.1f} por semana). Eventos previos: {len(h)}. "
              f"Rol: {cuenta(h['role'], 2)}.",
              "- Por hora, % de su historia: " + " ".join(
                  f"{k:02d}h {v:.0f}" for k, v in (h["hora"].value_counts(normalize=True).sort_index() * 100).items() if v >= 1),
              f"- Por día de semana, %: {pct(pd.to_datetime(h['fecha']).dt.dayofweek, 7, 0, lambda x: DIAS[x][:2])}",
              f"- Tipos habituales, %: {pct(h['type'])}",
              f"- Carpetas habituales, % (de {h['carpeta'].nunique()} distintas): "
              f"{pct(h['carpeta'].dropna(), 6, fmt=lambda x: corto('/' + x))}"]
    else:
        L.append("- **Sin historia previa: es el primer día de este usuario.**")

    gaps = d["time"].diff().dt.total_seconds().dropna()
    por_hora = d["hora"].value_counts().sort_index()
    L += ["", "## El día",
          f"- Eventos: {len(d)}. Primero {d['hms'].iloc[0]}, último {d['hms'].iloc[-1]}. "
          f"Minutos activos: {hoy['minutos_activos']}. Máximo en un minuto: {hoy['max_por_minuto']}. "
          f"Mediana entre eventos: {gaps.median() if len(gaps) else 0:.0f} s.",
          f"- Por tipo: {cuenta(d['type'], 12)}",
          "- Por hora: " + " ".join(f"{k:02d}h {v}" for k, v in por_hora.items())]
    if len(h) >= 200:
        hist = h["hora"].value_counts(normalize=True)
        raras = d[~d["hora"].isin(hist[hist >= 0.02].index)]
        sem = (pd.to_datetime(h["fecha"]).dt.dayofweek == dia_sem).mean() * 100
        L.append(f"- Eventos en horas raras para este usuario (< 2 % de su historia): {len(raras)} "
                 f"({len(raras) / len(d) * 100:.0f} %). {DIAS[dia_sem].capitalize()}: {sem:.0f} % de su historia.")
    else:
        L.append("- Horas raras: historia insuficiente (< 200 eventos previos).")
    L.append(f"- Rutas distintas: {hoy['rutas']} (nuevas {hoy['rutas_nuevas']}). Directorios: {hoy['directorios']} "
             f"(nuevos {d.loc[d['dir_nueva'], 'dir'].nunique()}). Carpetas raíz: {hoy['raices']} "
             f"(nuevas {hoy['raices_nuevas']}).")
    top, antes_c = d["carpeta"].value_counts().head(8), h["carpeta"].value_counts()
    if len(top):
        L.append("- Carpetas más tocadas: " + " · ".join(
            f"{marcar(d, 'carpeta', k)} {v} ({cuenta(d.loc[d['carpeta'] == k, 'type'], 3)}; antes {antes_c.get(k, 0)})"
            for k, v in top.items())
            + (f" · (+{d['carpeta'].nunique() - 8} más)" if d["carpeta"].nunique() > 8 else ""))
    cuentas = set(d.loc[d["type"].str.startswith("login"), "p_user"].dropna()) - set(d["uid"])
    n = d["type"].value_counts()
    L.append(f"- Logins: intentos {n.get('login_attempt', 0)}, éxitos {n.get('login_successful', 0)}, "
             f"fallos {n.get('login_failed', 0)}. Otras cuentas en los logins: {len(cuentas)}. "
             f"IPs distintas en fallos: {d.loc[d['type'] == 'login_failed', 'ip'].nunique()}. "
             f"País: {cuenta(d['pais'], 3)}.")

    L += ["", "## Desvío contra sus 30 días activos previos",
          "| medida | día | mediana | p90 | máx. historia | días previos con igual o más |", "|---|---|---|---|---|---|"]
    for c in dias.columns:
        if len(prev):
            L.append(f"| {c.replace('_', ' ')} | {hoy[c]} | {base[c].median():.0f} | {base[c].quantile(0.9):.0f} | "
                     f"{prev[c].max()} | {int((prev[c] >= hoy[c]).sum()) if hoy[c] else '—'} |")
        else:
            L.append(f"| {c.replace('_', ' ')} | {hoy[c]} | — | — | — | — |")

    L += ["", "## Operaciones sensibles"]
    sens = d[~d["type"].isin(RUTINA + MASIVOS)]
    previas = pd.Series(h["path"].dropna().unique(), dtype=str)

    def contenido(params) -> str:
        """Cuanto conocia ya el usuario bajo la carpeta compartida: separa 'carpeta recien creada' de 'arbol grande'."""
        try:
            q = json.loads(params) if params else {}
        except ValueError:
            return ""
        destino = q.get("fileTarget") or q.get("path")
        if not isinstance(destino, str) or not destino.strip("/"):
            return ""
        ultimo = "/" + destino.strip("/").split("/")[-1]  # la misma carpeta aparece bajo prefijos distintos
        return f" [bajo esa carpeta: {int((previas.str.endswith(ultimo) | previas.str.contains(ultimo + '/', regex=False)).sum())} rutas previas]"

    txt = sens["type"] + "` " + sens["params"].map(detalle)
    grupos = list(sens.groupby((txt != txt.shift()).cumsum()))  # repeticiones seguidas, en una linea
    for _, g in grupos[:40]:
        veces = f" ×{len(g)} hasta {g['hms'].iloc[-1]}" if len(g) > 1 else ""
        L.append(f"- {g['hms'].iloc[0]} `{g['type'].iloc[0]}` {detalle(g['params'].iloc[0])}"
                 f"{contenido(g['params'].iloc[0])}{veces}")
    if len(grupos) > 40:
        L.append(f"- … y {sum(len(g) for _, g in grupos[40:])} más: {cuenta(pd.concat([g for _, g in grupos[40:]])['type'])}")
    if len(sens):  # enmienda 1 de 11j_: sin esto no se sabe si compartir o sacar una clave es habitual en el usuario
        hs = h[h["type"].isin(sens["type"].unique())]
        L.append("- En su historia previa (veces / días): " + " · ".join(
            f"{t} {int((hs['type'] == t).sum())} / {hs.loc[hs['type'] == t, 'fecha'].nunique()}" for t in sens["type"].unique()))
    for t in MASIVOS:
        m = d[d["type"] == t]
        if not len(m):
            continue
        antes = int((h["type"] == t).sum())
        cab = f"- `{t}` ×{len(m)}, de {m['hms'].iloc[0]} a {m['hms'].iloc[-1]} (en su historia previa: {antes}). "
        if t == "admin_settings_changed":
            L.append(cab + "Claves: " + cuenta(m["params"].map(lambda x: "/".join(
                str(json.loads(x).get(k, "")) for k in ("app", "key"))), 5))
        elif m["dir"].notna().any():
            L.append(cab + "Directorios: " + cuenta(m["dir"].dropna(), 5, lambda x: marcar(m, "dir", x)))
        else:
            L.append(cab.rstrip())
        if t in ("file_renamed", "file_copied"):
            L += [f"  - {e['hms']} {detalle(e['params'])}" for _, e in m.head(5).iterrows()]
    if len(L) and L[-1] == "## Operaciones sensibles":
        L.append("- Ninguna.")

    r = rachas(d)
    L += ["", f"## Línea de tiempo ({len(r)} rachas)"]
    if len(r) <= 70:
        L += [f"- {x}" for _, x in r]
    else:  # dia largo: una linea por hora y las rachas mas largas
        for hora, g in d.groupby("hora"):
            partes = [f"{t} ×{len(x)} en {cuenta(x['carpeta'].dropna(), 2, lambda k: marcar(x, 'carpeta', k)) or '—'}"
                      for t, x in sorted(g.groupby("type"), key=lambda kv: -len(kv[1]))[:3]]
            L.append(f"- {hora:02d}h ({len(g)}): " + "; ".join(partes))
        largas = sorted(sorted(range(len(r)), key=lambda i: -r[i][0])[:10])
        L += ["", "Rachas más largas, en orden:"] + [f"- {r[i][1]}" for i in largas]

    L += ["", "## Días activos vecinos",
          "| fecha | día | eventos | rutas | rutas nuevas | raíces nuevas | borrados | compartir | admin | fallos login | fuera 7-20 |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    i = dias.index.get_loc(fecha)
    for f_, v in dias.iloc[max(0, i - 3): i + 4].iterrows():
        marca = " **(este)**" if f_ == fecha else ""
        L.append(f"| {f_}{marca} | {DIAS[pd.Timestamp(f_).dayofweek][:2]} | {v['eventos']} | {v['rutas']} | "
                 f"{v['rutas_nuevas']} | {v['raices_nuevas']} | {v['borrados']} | {v['compartir']} | {v['admin']} | "
                 f"{v['fallos_login']} | {v['fuera_7_20']} |")
    assert sum(d["type"].value_counts()) == hoy["eventos"] == len(d)
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    ap.add_argument("--casos", default="casos.csv")
    ap.add_argument("--salida", default="fichas")
    a = ap.parse_args()
    casos = pd.read_csv(a.dir / a.casos, dtype=str)
    mapa = pd.read_csv(a.dir / "mapa_uid.csv", dtype=str)
    ev = cargar(a.dir, mapa["uid"].tolist())
    out = a.dir / a.salida
    out.mkdir(exist_ok=True)
    a_uid = dict(zip(mapa["usuario"], mapa["uid"]))
    for usuario, g in casos.groupby("usuario"):
        u, dias = preparar(ev[ev["uid"] == a_uid[usuario]].copy())
        for _, c in g.iterrows():
            txt = ficha(c["caso_id"], usuario, c["fecha"], u, dias)
            for m, real in a_uid.items():  # ningun nombre real de usuario llega a la ficha
                txt = txt.replace(real, m)
            assert not any(p in txt.lower() for p in PROHIBIDAS), (c["caso_id"], [p for p in PROHIBIDAS if p in txt.lower()])
            (out / f"{c['caso_id']}.md").write_text(txt, encoding="utf-8")
    print(f"{len(casos)} fichas en {out}")


if __name__ == "__main__":
    main()
