
"""BIOMED - Prototipo web académico.
Ejecución local: python app/app.py
Despliegue: Gunicorn
"""

import os
import json
import math
import secrets
from datetime import datetime
from functools import wraps
from pathlib import Path
from hmac import compare_digest

from flask import (
    Flask, flash, redirect, render_template,
    request, session, url_for, abort
)


RAIZ = Path(__file__).resolve().parent.parent

RUTA_JSON = RAIZ / "config" / "rangos_diagnostico_molecular.json"
RUTA_HISTORIAL = RAIZ / "data" / "historial.json"

EN_RENDER = os.environ.get("RENDER") == "true"

app = Flask(__name__)

app.secret_key = (
    os.environ.get("SECRET_KEY")
    or secrets.token_hex(32)
)

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=EN_RENDER,
    SESSION_COOKIE_SAMESITE="Lax"
)


USUARIOS = {
    "marjoret": {
        "clave": os.environ.get("BIOMED_CLAVE_MARJORET"),
        "nombre": "Marjoret Lopez",
        "rol": "Salud Ocupacional"
    },
    "sebastian": {
        "clave": os.environ.get("BIOMED_CLAVE_SEBASTIAN"),
        "nombre": "Sebastian Gomez",
        "rol": "Laboratorio Clínico"
    },
    "bryam": {
        "clave": os.environ.get("BIOMED_CLAVE_BRYAM"),
        "nombre": "Bryam Pacheco",
        "rol": "Integraciones"
    }
}



def leer_config():
    return json.loads(
        RUTA_JSON.read_text(encoding="utf-8")
    )


def guardar_config(datos):
    RUTA_JSON.write_text(
        json.dumps(
            datos, indent=2, ensure_ascii=False,
            allow_nan=False
        ) + "\n",
        encoding="utf-8"
    )


def leer_historial():
    if RUTA_HISTORIAL.exists():
        return json.loads(
            RUTA_HISTORIAL.read_text(encoding="utf-8")
        )
    return []


def registrar(accion, codigo, antes, despues):
    historial = leer_historial()

    historial.insert(0, {
        "fecha": datetime.now().strftime(
            "%d/%m/%Y %H:%M:%S"
        ),
        "usuario": session.get("usuario", "-"),
        "accion": accion,
        "codigo": codigo,
        "antes": antes,
        "despues": despues
    })

    RUTA_HISTORIAL.parent.mkdir(
        parents=True, exist_ok=True
    )

    RUTA_HISTORIAL.write_text(
        json.dumps(
            historial, indent=2,
            ensure_ascii=False,
            allow_nan=False
        ),
        encoding="utf-8"
    )


def validar_rango(minimo, maximo):
    try:
        minimo = float(minimo)
        maximo = float(maximo)

    except (TypeError, ValueError):
        return None, "Los límites deben ser numéricos."

    if not math.isfinite(minimo) or not math.isfinite(maximo):
        return None, "Los límites deben ser números finitos."

    if minimo > maximo:
        return None, "El mínimo no puede ser mayor que el máximo."

    return (minimo, maximo), None


def numero(x):
    return int(x) if float(x).is_integer() else x


def login_requerido(f):
    @wraps(f)
    def interno(*a, **k):
        if session.get("usuario") not in USUARIOS:
            flash("Inicia sesión para continuar.", "error")
            return redirect(url_for("login"))

        return f(*a, **k)

    return interno



@app.before_request
def verificar_origen():
    if request.method == "POST":
        origen = request.headers.get("Origin")
        esperado = request.host_url.rstrip("/")

        if EN_RENDER:
            esperado = esperado.replace(
                "http://", "https://", 1
            )

        if origen != esperado:
            abort(403)



@app.route("/")
def inicio():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        u = request.form.get(
            "usuario", ""
        ).strip().lower()

        c = request.form.get("clave", "")

        clave = USUARIOS.get(u, {}).get("clave")

        if clave and compare_digest(
            clave.encode("utf-8"),
            c.encode("utf-8")
        ):
            session.clear()
            session["usuario"] = u

            return redirect(url_for("panel"))

        flash(
            "Usuario o contraseña incorrectos.",
            "error"
        )

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("inicio"))


@app.route("/panel")
@login_requerido
def panel():

    cfg = leer_config()

    return render_template(
        "panel.html",
        cfg=cfg,
        user=USUARIOS[session["usuario"]],
        n_hist=len(leer_historial())
    )


@app.route("/parametros", methods=["GET", "POST"])
@login_requerido
def parametros():

    cfg = leer_config()

    if request.method == "POST":

        codigo = request.form["codigo"].strip().upper()

        rango, error = validar_rango(
            request.form["minimo"],
            request.form["maximo"]
        )

        if not codigo or not request.form["nombre"].strip():

            error = "Código y nombre son obligatorios."

        elif any(
            p["codigo"].upper() == codigo
            for p in cfg["parametros"]
        ):

            error = "Ya existe un parámetro con ese código."

        if error:

            flash(error, "error")

        else:

            nuevo = {
                "codigo": codigo,
                "nombre": request.form["nombre"].strip(),
                "descripcion": request.form["descripcion"].strip(),
                "rango_referencia": {
                    "minimo": numero(rango[0]),
                    "maximo": numero(rango[1]),
                    "unidad": request.form["unidad"].strip() or "índice"
                },
                "estado": "activo"
            }

            cfg["parametros"].append(nuevo)

            guardar_config(cfg)

            registrar(
                "Creación",
                codigo,
                None,
                nuevo["rango_referencia"]
            )

            flash(
                f"Parámetro {codigo} registrado.",
                "ok"
            )

        return redirect(url_for("parametros"))

    return render_template(
        "parametros.html",
        cfg=cfg
    )


@app.route(
    "/parametros/<codigo>/editar",
    methods=["GET", "POST"]
)
@login_requerido
def editar(codigo):

    cfg = leer_config()

    p = next(
        (
            x for x in cfg["parametros"]
            if x["codigo"] == codigo
        ),
        None
    )

    if p is None:

        flash("Parámetro no encontrado.", "error")

        return redirect(url_for("parametros"))

    if request.method == "POST":

        rango, error = validar_rango(
            request.form["minimo"],
            request.form["maximo"]
        )

        if error:

            flash(error, "error")

        else:

            antes = dict(p["rango_referencia"])

            p["rango_referencia"].update(
                minimo=numero(rango[0]),
                maximo=numero(rango[1]),
                unidad=(
                    request.form["unidad"].strip()
                    or antes["unidad"]
                )
            )

            guardar_config(cfg)

            registrar(
                "Edición de rango",
                codigo,
                antes,
                p["rango_referencia"]
            )

            flash(
                "Rango actualizado y registrado en el historial.",
                "ok"
            )

            return redirect(url_for("parametros"))

    return render_template(
        "editar.html",
        p=p
    )


@app.route("/historial")
@login_requerido
def historial():

    return render_template(
        "historial.html",
        historial=leer_historial()
    )


@app.route("/reporte")
@login_requerido
def reporte():

    return render_template(
        "reporte.html",
        cfg=leer_config(),
        user=USUARIOS[session["usuario"]],
        ahora=datetime.now().strftime(
            "%d/%m/%Y %H:%M"
        )
    )



@app.route("/health")
def health():
    return {"status": "ok", "sistema": "BIOMED"}



if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
