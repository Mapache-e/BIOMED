"""BIOMED - prototipo web (datos ficticios, fines académicos).
Ejecutar desde la raíz del repo:  python app/app.py
"""
import json
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import (Flask, flash, redirect, render_template, request,
                   session, url_for)

RAIZ = Path(__file__).resolve().parent.parent
RUTA_JSON = RAIZ / "config" / "rangos_diagnostico_molecular.json"
RUTA_HISTORIAL = RAIZ / "data" / "historial.json"

app = Flask(__name__)
app.secret_key = "biomed-academico"  # solo para el prototipo

# Usuarios de prueba (ficticios)
USUARIOS = {
    "marjoret": {"clave": "biomed123", "nombre": "Marjoret Lopez", "rol": "Salud Ocupacional"},
    "sebastian": {"clave": "biomed123", "nombre": "Sebastian Gomez", "rol": "Laboratorio Clínico"},
    "bryam": {"clave": "biomed123", "nombre": "Bryam Pacheco", "rol": "Integraciones"},
}


# ---------- utilidades ----------
def leer_config():
    return json.loads(RUTA_JSON.read_text(encoding="utf-8"))


def guardar_config(datos):
    RUTA_JSON.write_text(json.dumps(datos, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def leer_historial():
    if RUTA_HISTORIAL.exists():
        return json.loads(RUTA_HISTORIAL.read_text(encoding="utf-8"))
    return []


def registrar(accion, codigo, antes, despues):
    historial = leer_historial()
    historial.insert(0, {
        "fecha": datetime.now().strftime("%d/%m/%Y %H:%M:%S"),
        "usuario": session.get("usuario", "-"),
        "accion": accion, "codigo": codigo,
        "antes": antes, "despues": despues,
    })
    RUTA_HISTORIAL.write_text(json.dumps(historial, indent=2, ensure_ascii=False), encoding="utf-8")


def validar_rango(minimo, maximo):
    """Misma regla técnica del validador: numéricos y mínimo <= máximo."""
    try:
        minimo, maximo = float(minimo), float(maximo)
    except (TypeError, ValueError):
        return None, "Los límites deben ser numéricos."
    if minimo > maximo:
        return None, "El mínimo no puede ser mayor que el máximo."
    return (minimo, maximo), None


def numero(x):
    return int(x) if float(x).is_integer() else x


def login_requerido(f):
    @wraps(f)
    def interno(*a, **k):
        if "usuario" not in session:
            flash("Inicia sesión para continuar.", "error")
            return redirect(url_for("login"))
        return f(*a, **k)
    return interno


# ---------- rutas ----------
@app.route("/")
def inicio():
    return render_template("index.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form.get("usuario", "").strip().lower()
        c = request.form.get("clave", "")
        if u in USUARIOS and USUARIOS[u]["clave"] == c:
            session["usuario"] = u
            return redirect(url_for("panel"))
        flash("Usuario o contraseña incorrectos.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("inicio"))


@app.route("/panel")
@login_requerido
def panel():
    cfg = leer_config()
    return render_template("panel.html", cfg=cfg, user=USUARIOS[session["usuario"]],
                           n_hist=len(leer_historial()))


@app.route("/parametros", methods=["GET", "POST"])
@login_requerido
def parametros():
    cfg = leer_config()
    if request.method == "POST":  # registrar parámetro nuevo (Issue #7)
        codigo = request.form["codigo"].strip().upper()
        rango, error = validar_rango(request.form["minimo"], request.form["maximo"])
        if not codigo or not request.form["nombre"].strip():
            error = "Código y nombre son obligatorios."
        elif any(p["codigo"].upper() == codigo for p in cfg["parametros"]):
            error = "Ya existe un parámetro con ese código."
        if error:
            flash(error, "error")
        else:
            nuevo = {"codigo": codigo, "nombre": request.form["nombre"].strip(),
                     "descripcion": request.form["descripcion"].strip(),
                     "rango_referencia": {"minimo": numero(rango[0]), "maximo": numero(rango[1]),
                                          "unidad": request.form["unidad"].strip() or "índice"},
                     "estado": "activo"}
            cfg["parametros"].append(nuevo)
            guardar_config(cfg)
            registrar("Creación", codigo, None, nuevo["rango_referencia"])
            flash(f"Parámetro {codigo} registrado.", "ok")
        return redirect(url_for("parametros"))
    return render_template("parametros.html", cfg=cfg)


@app.route("/parametros/<codigo>/editar", methods=["GET", "POST"])
@login_requerido
def editar(codigo):
    cfg = leer_config()
    p = next((x for x in cfg["parametros"] if x["codigo"] == codigo), None)
    if p is None:
        flash("Parámetro no encontrado.", "error")
        return redirect(url_for("parametros"))
    if request.method == "POST":  # editar rango (Issue #8)
        rango, error = validar_rango(request.form["minimo"], request.form["maximo"])
        if error:
            flash(error, "error")
        else:
            antes = dict(p["rango_referencia"])
            p["rango_referencia"].update(minimo=numero(rango[0]), maximo=numero(rango[1]),
                                         unidad=request.form["unidad"].strip() or antes["unidad"])
            guardar_config(cfg)
            registrar("Edición de rango", codigo, antes, p["rango_referencia"])
            flash("Rango actualizado y registrado en el historial.", "ok")
            return redirect(url_for("parametros"))
    return render_template("editar.html", p=p)


@app.route("/historial")
@login_requerido
def historial():  # Issue #10
    return render_template("historial.html", historial=leer_historial())


@app.route("/reporte")
@login_requerido
def reporte():  # Issue #12 (se imprime/guarda como PDF desde el navegador)
    return render_template("reporte.html", cfg=leer_config(),
                           user=USUARIOS[session["usuario"]],
                           ahora=datetime.now().strftime("%d/%m/%Y %H:%M"))


if __name__ == "__main__":
    app.run(debug=True)
