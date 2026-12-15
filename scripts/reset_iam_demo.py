"""Deja un usuario de Keycloak como al principio de la escena IAM (Escena 7 del
manual de grabacion): sin `ueba_risk_level`, sin OTP enrolado y sin sesiones.

`POST /usuarios/{uid}/reset` solo limpia el estado de la API (Redis); el
atributo y el OTP viven en Keycloak y sin esto la toma siguiente arranca con
el usuario ya marcado. Mismo aislamiento que `manage_agent_key.py`: no importa
`api/`, habla directo con la Admin REST API usando el client `scoring-api`
(KEYCLOAK_* del `.env` de la raiz).

    python scripts/reset_iam_demo.py --uid demo-pfi

Contra el Keycloak de AWS: la consola/Admin API no se publican por Caddy, asi
que abrir un port-forward (aws ssm start-session --document-name
AWS-StartPortForwardingSession --parameters portNumber=8080,localPortNumber=8080
--target <instancia>) y pasar `--base-url http://127.0.0.1:8080/auth` mas el
client secret de la instancia en KEYCLOAK_CLIENT_SECRET.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
BASE = os.getenv("KEYCLOAK_BASE_URL", "http://127.0.0.1:8080")
REALM = os.getenv("KEYCLOAK_REALM") or "ueba-demo"
TIMEOUT = 5


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--uid", default="demo-pfi", help="username en Keycloak (= uid del agente)")
    p.add_argument("--base-url", default=BASE, help="default: KEYCLOAK_BASE_URL del .env")
    args = p.parse_args(argv)
    base = args.base_url

    resp = requests.post(
        f"{base}/realms/{REALM}/protocol/openid-connect/token",
        data={
            "grant_type": "client_credentials",
            "client_id": os.getenv("KEYCLOAK_CLIENT_ID") or "scoring-api",
            "client_secret": os.getenv("KEYCLOAK_CLIENT_SECRET", ""),
        },
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    h = {"Authorization": f"Bearer {resp.json()['access_token']}"}
    admin = f"{base}/admin/realms/{REALM}/users"

    users = requests.get(admin, params={"username": args.uid, "exact": "true"}, headers=h, timeout=TIMEOUT).json()
    if not users:
        print(f"ERROR: {args.uid!r} no existe en el realm {REALM!r}", file=sys.stderr)
        return 1
    user = users[0]
    url = f"{admin}/{user['id']}"

    attributes = {k: v for k, v in (user.get("attributes") or {}).items() if k != "ueba_risk_level"}
    requests.put(url, json={**user, "attributes": attributes}, headers=h, timeout=TIMEOUT).raise_for_status()

    otps = [c for c in requests.get(f"{url}/credentials", headers=h, timeout=TIMEOUT).json() if c["type"] == "otp"]
    for c in otps:
        requests.delete(f"{url}/credentials/{c['id']}", headers=h, timeout=TIMEOUT).raise_for_status()

    requests.post(f"{url}/logout", headers=h, timeout=TIMEOUT).raise_for_status()
    print(f"{args.uid}: ueba_risk_level borrado, {len(otps)} OTP borrado(s), sesiones cerradas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
