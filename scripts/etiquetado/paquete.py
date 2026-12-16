"""Paquete para el analista: planilla, página de revisión y zip.

  python scripts/etiquetado/paquete.py --dir data/sandbox/20261111/etiquetado

Lee las etiquetas congeladas, casos.csv y las fichas ya generadas. No lee la clave ni ningún score: el analista
ve la etiqueta provisional y su evidencia, no si el día fue alerta. La fuente de verdad es planilla_analista.csv;
revision.html es una forma cómoda de llenarla (un archivo, sin servidor ni librerías, exporta el mismo CSV).
"""
import argparse
import json
import zipfile
import sys
from pathlib import Path

import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "etiquetado"))
import etiquetas  # noqa: E402


DOC = Path("docs/etiquetado")
ANALISTA = ["analista_confirma", "veredicto_analista", "categoria_analista", "comentario", "analista", "fecha_revision"]
PROHIBIDAS = ("score", "nivel", "hibrido", "risk_", "alerta", "estrato", "novedad")  # las mismas de fichas.py

HTML = r"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Revisión de etiquetas</title>
<style>
:root{--fondo:#f6f5f1;--panel:#fff;--tinta:#1d2430;--suave:#5b6675;--linea:#d9d6cd;--acento:#1f5fa8;--ok:#1b6b3a;--mal:#a3341c;--duda:#8a5a00}
@media (prefers-color-scheme:dark){:root{--fondo:#14171c;--panel:#1c2027;--tinta:#e6e8ec;--suave:#9aa4b2;--linea:#333a45;--acento:#7fb2f0;--ok:#6fcf97;--mal:#f08a70;--duda:#e5b567}}
*{box-sizing:border-box}body{margin:0;background:var(--fondo);color:var(--tinta);font:15px/1.45 system-ui,sans-serif}
header{padding:10px 16px;border-bottom:1px solid var(--linea);display:flex;gap:12px;flex-wrap:wrap;align-items:center;background:var(--panel)}
header h1{font-size:16px;margin:0 8px 0 0}main{display:grid;grid-template-columns:260px 1fr;min-height:calc(100vh - 54px)}
nav{border-right:1px solid var(--linea);overflow:auto;max-height:calc(100vh - 54px);background:var(--panel)}
nav button{display:flex;justify-content:space-between;gap:8px;width:100%;padding:6px 12px;border:0;border-bottom:1px solid var(--linea);background:none;color:inherit;font:inherit;text-align:left;cursor:pointer}
nav button[aria-current=true]{background:var(--fondo);font-weight:600}nav small{color:var(--suave)}
section{padding:16px;min-width:0}pre{background:var(--panel);border:1px solid var(--linea);border-radius:6px;padding:12px;overflow:auto;font:13px/1.4 ui-monospace,Consolas,monospace}
.etq{background:var(--panel);border:1px solid var(--linea);border-left:4px solid var(--acento);border-radius:6px;padding:12px;margin-bottom:12px}
.etq dl{display:grid;grid-template-columns:max-content 1fr;gap:4px 12px;margin:8px 0 0}.etq dt{color:var(--suave)}.etq dd{margin:0}
.merece_revision{color:var(--mal);font-weight:600}.no_merece{color:var(--ok);font-weight:600}.no_se_puede_saber{color:var(--duda);font-weight:600}
.fila{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}
button.acc,select,input,textarea{font:inherit;color:inherit;background:var(--panel);border:1px solid var(--linea);border-radius:6px;padding:6px 10px}
button.acc{cursor:pointer}button.acc[aria-pressed=true]{border-color:var(--acento);box-shadow:0 0 0 2px var(--acento) inset}
textarea{width:100%;min-height:56px}label{color:var(--suave)}:focus-visible{outline:2px solid var(--acento);outline-offset:2px}
@media (max-width:760px){main{grid-template-columns:1fr}nav{max-height:180px;border-right:0;border-bottom:1px solid var(--linea)}}
</style></head><body>
<header><h1>Revisión de etiquetas</h1>
<label>Analista <input id="quien" size="14" autocomplete="name"></label>
<label>Ver <select id="filtro"><option value="todos">todos</option><option value="pend">pendientes</option><option value="marcados">no «no_merece» o confianza 1</option><option value="corr">corregidos</option></select></label>
<span id="avance" role="status"></span><button class="acc" id="exportar">Exportar CSV</button></header>
<main><nav id="lista" aria-label="Casos"></nav><section id="caso" aria-live="polite"></section></main>
<script id="datos" type="application/json">__DATOS__</script>
<script>
const D=JSON.parse(document.getElementById('datos').textContent),V=['merece_revision','no_merece','no_se_puede_saber'],C=__CATS__;
const K='revision-etiquetas-clue';let R={},q='';try{R=JSON.parse(localStorage.getItem(K))||{}}catch(e){}
let actual=D[0].caso_id;const $=id=>document.getElementById(id),esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
function guardar(){try{localStorage.setItem(K,JSON.stringify(R))}catch(e){}}
try{q=localStorage.getItem(K+'-quien')||''}catch(e){}$('quien').value=q;$('quien').oninput=e=>{q=e.target.value;try{localStorage.setItem(K+'-quien',q)}catch(x){}};
function visibles(){const f=$('filtro').value;return D.filter(d=>{const r=R[d.caso_id];
 return f=='pend'?!r:f=='corr'?r&&r.confirma=='no':f=='marcados'?d.veredicto!='no_merece'||d.confianza=='1':true})}
function lista(){const v=visibles();$('lista').innerHTML=v.map(d=>{const r=R[d.caso_id];
 return `<button data-id="${d.caso_id}" aria-current="${d.caso_id==actual}"><span>${d.caso_id} <small>${d.usuario} ${d.fecha}</small></span><span class="${d.veredicto}">${r?(r.confirma=='si'?'✓':'✎'):'·'}</span></button>`}).join('');
 const n=Object.keys(R).length;$('avance').textContent=`${n} de ${D.length} revisados, ${Object.values(R).filter(r=>r.confirma=='no').length} corregidos`}
function opciones(l,s){return l.map(x=>`<option${x==s?' selected':''}>${x}</option>`).join('')}
function caso(){const d=D.find(x=>x.caso_id==actual),r=R[actual]||{};
 $('caso').innerHTML=`<h2>${d.caso_id} · ${d.usuario} · ${d.fecha}</h2>
 <div class="etq"><strong>Etiqueta propuesta:</strong> <span class="${d.veredicto}">${d.veredicto}</span>
 <dl><dt>Categoría</dt><dd>${esc(d.categoria)}${d.categoria_2?' + '+esc(d.categoria_2):''}</dd><dt>Severidad</dt><dd>${d.severidad} (0 a 3)</dd><dt>Confianza</dt><dd>${d.confianza} (1 a 3)</dd><dt>Motivo</dt><dd>${esc(d.motivo)}</dd><dt>Evidencia</dt><dd>${esc(d.evidencia)}</dd></dl></div>
 <div class="fila"><button class="acc" id="si" aria-pressed="${r.confirma=='si'}">Confirmo (c)</button><button class="acc" id="no" aria-pressed="${r.confirma=='no'}">Corrijo</button>
 <button class="acc" id="ant">← anterior (k)</button><button class="acc" id="sig">siguiente (j) →</button></div>
 <div id="corr" ${r.confirma=='no'?'':'hidden'}><div class="fila"><label>Veredicto <select id="v">${opciones(V,r.veredicto||d.veredicto)}</select></label>
 <label>Categoría <select id="c">${opciones(C,r.categoria||d.categoria)}</select></label></div></div>
 <label for="com">Comentario</label><textarea id="com">${esc(r.comentario||'')}</textarea><pre tabindex="0">${esc(d.ficha)}</pre>`;
 $('si').onclick=()=>{marcar({confirma:'si',veredicto:'',categoria:''});mover(1)};$('no').onclick=()=>marcar({confirma:'no',veredicto:$('v').value,categoria:$('c').value});
 $('ant').onclick=()=>mover(-1);$('sig').onclick=()=>mover(1);
 $('v').onchange=$('c').onchange=()=>{if((R[actual]||{}).confirma=='no')marcar({confirma:'no',veredicto:$('v').value,categoria:$('c').value},true)};
 $('com').onchange=e=>{if(R[actual]){R[actual].comentario=e.target.value;guardar()}else marcar({confirma:'',comentario:e.target.value},true)}}
function marcar(m,quieto){const com=$('com')?$('com').value:'';R[actual]=Object.assign({comentario:com,analista:q,fecha:new Date().toISOString().slice(0,10)},m);
 if(!R[actual].confirma&&!com)delete R[actual];guardar();lista();if(!quieto)caso()}
function mover(p){const v=visibles(),i=v.findIndex(d=>d.caso_id==actual),n=v[Math.max(0,Math.min(v.length-1,(i<0?0:i+p)))];if(n){actual=n.caso_id;lista();caso();
 const b=document.querySelector('nav [aria-current=true]');if(b)b.scrollIntoView({block:'nearest'})}}
$('lista').onclick=e=>{const b=e.target.closest('button');if(b){actual=b.dataset.id;lista();caso()}};$('filtro').onchange=()=>{const v=visibles();if(v.length&&!v.some(d=>d.caso_id==actual))actual=v[0].caso_id;lista();caso()};
document.onkeydown=e=>{if(/INPUT|TEXTAREA|SELECT/.test(e.target.tagName))return;if(e.key=='j')mover(1);if(e.key=='k')mover(-1);if(e.key=='c')$('si').click()};
$('exportar').onclick=()=>{const col=__COLS__,f=x=>'"'+String(x??'').replace(/"/g,'""')+'"';
 const filas=D.map(d=>{const r=R[d.caso_id]||{},o=Object.assign({},d,{analista_confirma:r.confirma||'',veredicto_analista:r.veredicto||'',categoria_analista:r.categoria||'',comentario:r.comentario||'',analista:r.analista||'',fecha_revision:r.fecha||''});return col.map(c=>f(o[c])).join(',')});
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['﻿'+col.join(',')+'\n'+filas.join('\n')+'\n'],{type:'text/csv'}));a.download='planilla_analista.csv';a.click()};
lista();caso();
</script></body></html>
"""

LEEME = """# Revisión de etiquetas de comportamiento (CLUE)

Gracias por revisar esto. Son **403 usuario-día** reales de una nube de archivos (logs seudonimizados). Para cada uno ya hay una etiqueta propuesta, hecha leyendo solo la ficha del día. Tu tarea es **confirmarla o corregirla**.

## La pregunta
> Con esta ficha delante, ¿un analista SOC razonable abriría el caso para mirarlo?

No se pregunta si hubo un ataque: no hay dueño de cuenta a quien preguntarle. Es juicio de triage.

- `merece_revision`: hay una señal concreta, fuera de lo habitual del usuario o riesgosa por sí misma, y la ficha no trae una explicación benigna evidente.
- `no_merece`: rutina, o un desvío que se explica solo. Si lo descartás como rutina en medio minuto, es `no_merece`.
- `no_se_puede_saber`: la cuenta casi no tiene historia o falta un dato que la ficha no puede traer.

Los criterios completos están en `protocolo_etiquetado.md` (secciones 3 a 5 y los casos ancla de la 9).

## Cómo hacerlo
1. Abrí `revision.html` con doble clic (no necesita internet ni instalar nada). Escribí tu nombre arriba.
2. Para cada caso: leé la etiqueta propuesta y la ficha. **Confirmo** si estás de acuerdo; **Corrijo** si no, y elegí el veredicto y la categoría que pondrías. El comentario es opcional, pero ayuda mucho cuando corregís.
3. El avance se guarda solo en ese navegador. Al terminar (o al cortar), **Exportar CSV** y devolvé el archivo `planilla_analista.csv`.

Si preferís una planilla, `planilla_analista.csv` tiene lo mismo: llená `analista_confirma` (si / no), y si es "no", `veredicto_analista` y `categoria_analista`. Las fichas están en `fichas/`.

## Cuánto lleva
Unas 4 a 5 horas todo. La mayoría son días de rutina que se confirman en segundos. Si tenés poco tiempo, usá el filtro **«no "no_merece" o confianza 1»**: son los 25 casos donde tu opinión pesa más. Después, lo que puedas del resto, en el orden en que aparecen (ya está mezclado).

## Tres avisos
- **Vas a ver la etiqueta propuesta antes de decidir.** Eso sesga hacia confirmar. Si algo te hace ruido, corregí sin culpa: una corrección vale más que diez confirmaciones.
- **No vas a ver qué hizo el sistema de detección ese día**, a propósito. No hace falta para responder la pregunta.
- En algunas evidencias hay una "nota fuera de ficha": es un dato de otro caso de esta misma tanda (por ejemplo, que otro usuario bajó la misma carpeta el mismo día). Usalo si te sirve.

## Cómo leer una ficha
Horas en hora de Viena. Los nombres de usuarios y carpetas son seudónimos. `*` = carpeta nunca vista antes en ese usuario. "antes N" = cuántas veces había tocado esa carpeta. La tabla de desvío compara el día con sus 30 días activos previos. En casi todas las cuentas hay un goteo de `admin_settings_changed` de `ldap`: es ruido del sistema, no una acción del usuario.
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, required=True)
    d = ap.parse_args().dir
    e = etiquetas.provisionales(dtype=str).fillna("")
    casos = pd.read_csv(d / "casos.csv", dtype=str)
    p = casos.merge(e, on="caso_id", validate="1:1").sort_values("caso_id")
    assert len(p) == 403
    texto = " ".join(p.motivo + " " + p.evidencia).lower()
    assert not any(w in texto for w in PROHIBIDAS), [w for w in PROHIBIDAS if w in texto]

    planilla = DOC / "planilla_analista.csv"
    if planilla.exists():  # nunca pisar lo que ya llenó el analista
        llenas = pd.read_csv(planilla, dtype=str).fillna("")[ANALISTA].ne("").any().any()
        assert not llenas, f"{planilla} ya tiene respuestas del analista: no se regenera"
    for c in ANALISTA:
        p[c] = ""
    p.to_csv(planilla, index=False, encoding="utf-8-sig")

    filas = p.drop(columns=ANALISTA).to_dict("records")
    for f in filas:
        f["ficha"] = (d / "fichas" / f"{f['caso_id']}.md").read_text(encoding="utf-8")
    cats = sorted(set(e.categoria) | {"permisos_admin"})
    html = (HTML.replace("__DATOS__", json.dumps(filas, ensure_ascii=False).replace("</", "<\\/"))
            .replace("__CATS__", json.dumps(cats)).replace("__COLS__", json.dumps(list(p.columns))))
    (d / "revision.html").write_text(html, encoding="utf-8")
    (d / "LEEME_analista.md").write_text(LEEME, encoding="utf-8")

    with zipfile.ZipFile(d / "paquete_analista.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for ruta, nombre in [(d / "LEEME_analista.md", "LEEME_analista.md"), (d / "revision.html", "revision.html"),
                             (planilla, "planilla_analista.csv"), (DOC / "protocolo_etiquetado.md", "protocolo_etiquetado.md")]:
            z.write(ruta, nombre)
        for f in sorted((d / "fichas").glob("C*.md")):
            z.write(f, f"fichas/{f.name}")
        nombres = z.namelist()
    assert len(nombres) == 4 + 403 and not any("clave" in n or "mapa" in n for n in nombres)
    print(f"planilla {planilla} · revision.html {(d / 'revision.html').stat().st_size // 1024} KB · zip {(d / 'paquete_analista.zip').stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
