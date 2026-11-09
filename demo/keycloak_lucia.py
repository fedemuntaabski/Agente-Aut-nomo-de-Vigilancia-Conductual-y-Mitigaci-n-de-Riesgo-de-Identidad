"""Corre EN LA EC2 (lo manda demo/_demo.ps1 por SSM): alta, reset y estado de Lucía en el Keycloak de la instancia.

Misma Admin REST API y mismo client `scoring-api` que scripts/reset_iam_demo.py, pero por 127.0.0.1:8080 dentro de
la instancia (la consola admin no se publica). Solo stdlib: la EC2 no tiene `requests` fuera del venv.
Lee KEYCLOAK_CLIENT_SECRET y KC_DEMO_PASSWORD del entorno (/etc/scoring/keycloak.env).

    python3 keycloak_lucia.py asegurar|reset|estado|sesion [uid]

`sesion` abre una sesion real de Lucia (password grant del client `admin-cli`) para comprobar en los ensayos que el
paso a critico la cierra sin navegador.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8080/auth"
REALM = "ueba-demo"


def pedir(metodo, url, token=None, cuerpo=None, form=None):
    data, headers = None, {}
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif cuerpo is not None:
        data = json.dumps(cuerpo).encode()
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = "Bearer " + token
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers, method=metodo), timeout=10) as r:
        txt = r.read().decode()
        return json.loads(txt) if txt else None


def main():
    accion, uid = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "lucia.fernandez")
    tok = pedir("POST", f"{BASE}/realms/{REALM}/protocol/openid-connect/token", form={
        "grant_type": "client_credentials", "client_id": "scoring-api",
        "client_secret": os.environ["KEYCLOAK_CLIENT_SECRET"]})["access_token"]
    users = f"{BASE}/admin/realms/{REALM}/users"
    encontrados = pedir("GET", users + "?" + urllib.parse.urlencode({"username": uid, "exact": "true"}), tok)

    if accion == "asegurar" and not encontrados:
        nombre, apellido = (uid.split(".") + [""])[:2]
        pedir("POST", users, tok, {
            "username": uid, "enabled": True, "firstName": nombre.capitalize(), "lastName": apellido.capitalize(),
            "email": f"{uid}@pyme-demo.example", "emailVerified": True,
            "attributes": {"role": ["Administrativa"], "department": ["Administracion"]}})
        encontrados = pedir("GET", users + "?" + urllib.parse.urlencode({"username": uid, "exact": "true"}), tok)
        print(f"{uid}: creado en el realm {REALM}")
    if not encontrados:
        print(f"ERROR: {uid} no existe en el realm {REALM}")
        return 1
    user = encontrados[0]
    url = f"{users}/{user['id']}"

    if accion == "asegurar":
        pedir("PUT", url + "/reset-password", tok, {"type": "password", "temporary": False,
                                                    "value": os.environ["KC_DEMO_PASSWORD"]})
        accion = "reset"
    if accion == "reset":
        attrs = {k: v for k, v in (user.get("attributes") or {}).items() if k != "ueba_risk_level"}
        pedir("PUT", url, tok, {**user, "attributes": attrs})
        otps = [c for c in pedir("GET", url + "/credentials", tok) if c["type"] == "otp"]
        for c in otps:
            pedir("DELETE", f"{url}/credentials/{c['id']}", tok)
        pedir("POST", url + "/logout", tok)
        print(f"{uid}: sin ueba_risk_level, {len(otps)} OTP borrado(s), sesiones cerradas")
    if accion == "sesion":
        pedir("POST", f"{BASE}/realms/{REALM}/protocol/openid-connect/token", form={
            "grant_type": "password", "client_id": "admin-cli", "username": uid,
            "password": os.environ["KC_DEMO_PASSWORD"]})
    user = pedir("GET", url, tok)
    creds = [c["type"] for c in pedir("GET", url + "/credentials", tok)]
    sesiones = pedir("GET", url + "/sessions", tok)
    print(json.dumps({"uid": uid, "ueba_risk_level": (user.get("attributes") or {}).get("ueba_risk_level"),
                      "role": (user.get("attributes") or {}).get("role"), "credenciales": creds,
                      "sesiones": len(sesiones)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
