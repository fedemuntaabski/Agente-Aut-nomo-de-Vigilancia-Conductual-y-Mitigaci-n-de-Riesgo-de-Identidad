// CloudFront Function (viewer-request) asociada unicamente al behavior POR DEFECTO
// (el bucket S3 del dashboard). NO se asocia a /api/*.
//
// El dashboard usa BrowserRouter: una recarga en /usuarios/abc pide esa clave a
// S3, que no existe. Esta funcion reescribe a /index.html toda ruta cuyo ultimo
// segmento no tiene extension, y deja pasar los assets reales (/assets/x.js,
// /favicon.svg), que si tienen.
//
// Por que una funcion y no custom_error_response 403/404 -> index.html: el mapeo
// de errores es global a la distribucion y tambien alcanzaba a las respuestas
// del origin de /api/*, asi que un 403 o 404 REAL de la API (key invalida, uid
// inexistente) llegaba al navegador y al agente como 200 + HTML. Con la funcion,
// solo el behavior de S3 se reescribe y los errores de la API pasan intactos.
//
// Un asset inexistente (con extension) sigue devolviendo el 403 de S3+OAC: es el
// comportamiento correcto.
function handler(event) {
    var request = event.request;
    var uri = request.uri;

    var ultimoSegmento = uri.substring(uri.lastIndexOf('/') + 1);
    if (ultimoSegmento.indexOf('.') === -1) {
        request.uri = '/index.html';
    }

    return request;
}
