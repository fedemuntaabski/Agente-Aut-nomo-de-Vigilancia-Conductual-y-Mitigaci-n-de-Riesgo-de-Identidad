
const {JSDOM} = require(require('path').resolve(process.argv[2], 'node_modules/jsdom'));
const fs = require('fs');
const html = fs.readFileSync(process.argv[3], 'utf8');
const dom = new JSDOM(html, {runScripts: 'dangerously', url: 'http://localhost/revision.html', pretendToBeVisual: true});
const w = dom.window, d = w.document;
let exportado = null;
w.URL.createObjectURL = b => { exportado = b; return 'blob:x'; };
w.HTMLAnchorElement.prototype.click = function(){};
w.confirm = () => true; w.alert = () => {};
const $ = id => d.getElementById(id);
const out = [];
out.push('avance inicial: ' + $('avance').textContent);
$('quien').value = 'prueba'; $('quien').dispatchEvent(new w.Event('input'));
const casos = [];
// caso 1: merece_revision completo
casos.push($('caso').querySelector('h2').textContent);
d.querySelector('[data-g=veredicto][data-v=merece_revision]').click();
const sel = $('cat'); sel.value = 'descarga_masiva'; sel.dispatchEvent(new w.Event('change'));
d.querySelector('[data-g=severidad][data-v="2"]').click();
d.querySelector('[data-g=confianza][data-v="2"]').click();
const com = $('com'); com.value = 'prueba, "con comillas", y coma'; com.dispatchEvent(new w.Event('change'));
$('sig').click();
// caso 2: no_merece por teclado
casos.push($('caso').querySelector('h2').textContent);
d.dispatchEvent(new w.KeyboardEvent('keydown', {key: '2', bubbles: true}));
$('cat').value = 'ninguna'; $('cat').dispatchEvent(new w.Event('change'));
d.querySelector('[data-g=confianza][data-v="3"]').click();
d.dispatchEvent(new w.KeyboardEvent('keydown', {key: 'j', bubbles: true}));
// caso 3: incompleto (sin confianza)
casos.push($('caso').querySelector('h2').textContent);
d.querySelector('[data-g=veredicto][data-v=no_se_puede_saber]').click();
$('cat').value = 'volumen_atipico'; $('cat').dispatchEvent(new w.Event('change'));
out.push('aviso incompleto: ' + $('falta').textContent);
out.push('avance: ' + $('avance').textContent);
// criterios
$('vercrit').click(); out.push('criterios visibles: ' + !$('criterios').hidden + ', tablas: ' + $('criterios').querySelectorAll('table').length);
// filtro pendientes
$('filtro').value = 'pend'; $('filtro').dispatchEvent(new w.Event('change'));
out.push('pendientes en lista: ' + $('lista').querySelectorAll('button').length);
$('exportar').click();
new Promise((res, rej) => { const fr = new w.FileReader(); fr.onload = () => res(fr.result); fr.onerror = rej; fr.readAsText(exportado); }).then(t => {
  fs.writeFileSync(process.argv[4], t);
  out.push('csv bytes: ' + t.length);
  // reimportar en una pagina nueva con storage vacio
  w.localStorage.clear();
  const dom2 = new JSDOM(html, {runScripts: 'dangerously', url: 'http://localhost/revision.html'});
  dom2.window.alert = () => {};
  const n = dom2.window.eval('importar')(t);
  out.push('importados en pagina limpia: ' + n + '; avance: ' + dom2.window.document.getElementById('avance').textContent);
  out.push('casos tocados: ' + casos.join(' | '));
  w.localStorage.clear(); dom2.window.localStorage.clear();
  console.log(out.join('\n'));
});
