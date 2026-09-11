// CloudFront Function (viewer-request) asociada unicamente al behavior /api/*.
//
// El dashboard llama a /api/usuarios, /api/eventos, /api/config/umbrales, etc.
// para que el navegador lo vea como same-origin y no bloquee la llamada por
// mixed content. La API, en cambio, monta sus rutas en la raiz: /usuarios,
// /eventos, /config/umbrales (ver api/app/scoring/routes.py). Esta funcion saca
// el prefijo antes de que el pedido salga hacia el origin EC2.
//
// No se usa uri.startsWith() a proposito: indexOf funciona en cualquier runtime
// de CloudFront Functions.
function handler(event) {
    var request = event.request;

    if (request.uri.indexOf('/api/') === 0) {
        request.uri = request.uri.substring(4);
    } else if (request.uri === '/api') {
        request.uri = '/';
    }

    return request;
}
