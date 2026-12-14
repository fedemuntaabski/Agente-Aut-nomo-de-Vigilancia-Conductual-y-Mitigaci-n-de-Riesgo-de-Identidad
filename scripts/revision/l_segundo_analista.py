"""Compara la planilla de un segundo analista (planilla_analista.csv, 14/12) con las etiquetas de la analista (ronda 1)
y recalcula la matriz del default (D1 + D5 + 3d) con R1-R3 sustituyendo sus veredictos. Solo lectura."""
import csv, collections, json, pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[2]
SALIDA = RAIZ / 'reports' / 'evaluacion_comparticion' / 'l_segundo_analista.json'


def leer(p):
    with open(RAIZ / p, encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def kappa(a, b):
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return round(po, 3), round((po - pe) / (1 - pe), 3)


def matriz(filas, y):
    tp = fp = fn = tn = 0
    for r, pos in zip(filas, y):
        a = r['alerta'] == 'True'
        tp += a and pos
        fp += a and not pos
        fn += (not a) and pos
        tn += (not a) and not pos
    return dict(TP=tp, FP=fp, FN=fn, TN=tn,
                precision=round(tp / (tp + fp), 3) if tp + fp else None,
                recall=round(tp / (tp + fn), 3) if tp + fn else None)


nueva = leer('planilla_analista.csv')
analista = {r['caso_id']: r['veredicto_final'] for r in leer('reports/matriz_confusion/etiquetas_finales.csv')}
union = leer('reports/evaluacion_comparticion/etiquetas_unidas_r3.csv')
caso = {(r['usuario'], r['fecha']): r['caso_id'] for r in nueva}
fila = {r['caso_id']: r for r in nueva}
pos = lambda v: v == 'merece_revision'

segundo = {}
for r in nueva:
    if r['analista_confirma'] == 'si':
        segundo[r['caso_id']] = r['veredicto']
    elif r['analista_confirma'] == 'no':
        segundo[r['caso_id']] = r['veredicto_analista']
ids = sorted(segundo)
A = [pos(analista[i]) for i in ids]
B = [pos(segundo[i]) for i in ids]
P = [pos(fila[i]['veredicto']) for i in ids]
automat = {i for i in ids if pos(segundo[i]) and fila[i]['categoria_analista'] == 'automatizacion'}

def y_con(sust, excluir=()):
    out = []
    for r in union:
        c = caso.get((r['usuario'], r['date'])) if r['ronda'] == 'R1' else None
        if c in sust:
            out.append(pos(sust[c]) and c not in excluir)
        else:
            out.append(r['y'] == 'True')
    return out

r1 = [r for r in union if r['ronda'] == 'R1']
sub = [r for r in r1 if caso[(r['usuario'], r['date'])] in segundo]
res = {
    'revisados': len(ids), 'total': len(nueva),
    'confirma': dict(collections.Counter(fila[i]['analista_confirma'] for i in ids)),
    'positivos_100': {'analista': sum(A), 'segundo': sum(B)},
    'acuerdo_kappa': {'segundo_vs_vani': kappa(A, B), 'propuesta_vs_vani': kappa(P, A), 'propuesta_vs_segundo': kappa(P, B)},
    'discrepancias': [{'caso': i, 'usuario': fila[i]['usuario'], 'fecha': fila[i]['fecha'], 'analista': analista[i], 'segundo': segundo[i],
                       'categoria_segundo': fila[i]['categoria_analista']} for i in ids if pos(analista[i]) != pos(segundo[i])],
    'matriz_100': {'analista': matriz(sub, [r['y'] == 'True' for r in sub]),
                   'segundo': matriz(sub, [pos(segundo[caso[(r['usuario'], r['date'])]]) for r in sub])},
    'matriz_union_r1_r3': {'analista': matriz(union, [r['y'] == 'True' for r in union]),
                           'segundo_en_sus_100': matriz(union, y_con(segundo)),
                           'segundo_sin_automatizacion': matriz(union, y_con(segundo, automat))},
}
SALIDA.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(res, ensure_ascii=False, indent=1))
