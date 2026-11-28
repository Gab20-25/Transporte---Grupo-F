"""API REST del sistema de Seguimiento de Transporte (Grupo F).

Lee el historial de PostgreSQL y la última posición de cada unidad desde Redis.
Todas las credenciales llegan por Docker secrets (archivos), nunca por código.
"""
import os
import socket
import threading
from contextlib import contextmanager
from datetime import datetime

import psycopg2
import psycopg2.errors
import psycopg2.extras
import psycopg2.pool
import redis
from flask import Flask, jsonify, request
from flask.json.provider import DefaultJSONProvider

SERVIDOR = socket.gethostname()  # identifica la réplica (sirve para demostrar el balanceo)
ESTADOS_ENVIO = ("pendiente", "en_transito", "entregado")


def leer_secreto(var_archivo, var_valor=None, defecto=None):
    """Devuelve el secreto guardado en el archivo indicado por `var_archivo`
    (p. ej. /run/secrets/db_password). Si no existe, usa `var_valor`."""
    ruta = os.getenv(var_archivo)
    if ruta:
        with open(ruta, encoding="utf-8") as f:
            return f.read().strip()
    return os.getenv(var_valor, defecto) if var_valor else defecto


class ProveedorJSON(DefaultJSONProvider):
    """Fechas en formato ISO 8601 (más fáciles de leer en JavaScript)."""

    @staticmethod
    def default(o):
        if isinstance(o, datetime):
            return o.isoformat()
        return DefaultJSONProvider.default(o)


app = Flask(__name__)
app.json = ProveedorJSON(app)
app.json.ensure_ascii = False

# ----------------------------------------------------------- conexiones
_pool = None
_pool_lock = threading.Lock()
_cache = None


def pool():
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                password = leer_secreto("DB_PASSWORD_FILE", "DB_PASSWORD")
                if not password:
                    raise RuntimeError("Falta la contraseña de la BD (DB_PASSWORD_FILE)")
                _pool = psycopg2.pool.ThreadedConnectionPool(
                    1, 10,
                    host=os.getenv("DB_HOST", "db"),
                    port=int(os.getenv("DB_PORT", "5432")),
                    dbname=os.getenv("DB_NAME", "transporte"),
                    user=os.getenv("DB_USER", "transporte"),
                    password=password,
                    connect_timeout=5,
                )
    return _pool


@contextmanager
def cursor():
    """Cursor con commit/rollback automático. Descarta conexiones rotas."""
    conn = pool().getconn()
    rota = False
    try:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            yield cur
        conn.commit()
    except (psycopg2.OperationalError, psycopg2.InterfaceError):
        rota = True
        raise
    except Exception:
        conn.rollback()
        raise
    finally:
        pool().putconn(conn, close=rota)


def cache():
    global _cache
    if _cache is None:
        _cache = redis.Redis(
            host=os.getenv("REDIS_HOST", "redis"),
            port=int(os.getenv("REDIS_PORT", "6379")),
            password=leer_secreto("REDIS_PASSWORD_FILE", "REDIS_PASSWORD"),
            decode_responses=True,
            socket_timeout=2,
            socket_connect_timeout=2,
        )
    return _cache


def posiciones_en_cache(ids):
    """Última posición de cada unidad según Redis: {id: {...}}. Vacío si Redis falla."""
    if not ids:
        return {}
    try:
        pipe = cache().pipeline()
        for uid in ids:
            pipe.hgetall(f"pos:{uid}")
        resultados = pipe.execute()
    except redis.RedisError:
        return {}
    salida = {}
    for uid, datos in zip(ids, resultados):
        if datos:
            salida[uid] = {
                "lat": float(datos["lat"]),
                "lng": float(datos["lng"]),
                "velocidad": float(datos["velocidad"]),
                "progreso": float(datos.get("progreso", 0)),
                "sentido": datos.get("sentido", "ida"),
                "actualizado": datos.get("actualizado"),
            }
    return salida


# ----------------------------------------------------------- utilidades HTTP
@app.after_request
def cabeceras(resp):
    resp.headers["X-Servido-Por"] = SERVIDOR
    resp.headers["Cache-Control"] = "no-store"
    return resp


def error(mensaje, codigo):
    return jsonify(error=mensaje), codigo


@app.errorhandler(psycopg2.OperationalError)
@app.errorhandler(psycopg2.pool.PoolError)
def bd_no_disponible(_e):
    return error("La base de datos no está disponible", 503)


@app.errorhandler(404)
def no_encontrado(_e):
    return error("Recurso no encontrado", 404)


@app.errorhandler(405)
def metodo_no_permitido(_e):
    return error("Método no permitido", 405)


# ----------------------------------------------------------- endpoints
@app.get("/api/health")
def health():
    estado = {"servidor": SERVIDOR, "db": "ok", "redis": "ok"}
    try:
        with cursor() as cur:
            cur.execute("SELECT 1")
    except Exception:
        estado["db"] = "error"
    try:
        cache().ping()
    except Exception:
        estado["redis"] = "error"
    sano = estado["db"] == "ok"  # sin Redis la API sigue funcionando (usa la BD)
    estado["status"] = "ok" if sano and estado["redis"] == "ok" else ("degradado" if sano else "error")
    return jsonify(estado), 200 if sano else 503


@app.get("/api/resumen")
def resumen():
    with cursor() as cur:
        cur.execute("SELECT estado, COUNT(*) AS total FROM envios GROUP BY estado")
        envios = {e: 0 for e in ESTADOS_ENVIO}
        envios.update({f["estado"]: f["total"] for f in cur.fetchall()})
        cur.execute("""SELECT COUNT(*) FILTER (WHERE estado = 'activa') AS activas,
                              COUNT(*) AS total FROM unidades""")
        unidades = cur.fetchone()
    return jsonify(envios=envios, unidades=unidades)


@app.get("/api/rutas")
def rutas():
    with cursor() as cur:
        cur.execute("SELECT id, nombre, origen, destino, puntos FROM rutas ORDER BY id")
        return jsonify(cur.fetchall())


SQL_UNIDADES = """
    SELECT u.id, u.placa, u.conductor, u.tipo, u.estado, u.ruta_id, r.nombre AS ruta,
           p.lat, p.lng, p.velocidad, p.registrado AS actualizado,
           (SELECT COUNT(*) FROM envios e
             WHERE e.unidad_id = u.id AND e.estado <> 'entregado') AS envios_activos
      FROM unidades u
      JOIN rutas r ON r.id = u.ruta_id
      LEFT JOIN LATERAL (
            SELECT lat, lng, velocidad, registrado FROM posiciones
             WHERE unidad_id = u.id ORDER BY registrado DESC LIMIT 1) p ON TRUE
"""


def con_posicion(filas):
    """Sustituye la posición guardada en BD por la de Redis (más reciente) si existe."""
    en_cache = posiciones_en_cache([f["id"] for f in filas])
    for f in filas:
        if f["id"] in en_cache:
            f.update(en_cache[f["id"]])
            f["fuente"] = "cache"
        else:
            f["fuente"] = "db" if f["lat"] is not None else None
    return filas


@app.get("/api/unidades")
def unidades():
    with cursor() as cur:
        cur.execute(SQL_UNIDADES + " ORDER BY u.id")
        return jsonify(con_posicion(cur.fetchall()))


@app.get("/api/unidades/<int:uid>")
def unidad(uid):
    with cursor() as cur:
        cur.execute(SQL_UNIDADES + " WHERE u.id = %s", (uid,))
        fila = cur.fetchone()
        if not fila:
            return error("Unidad no encontrada", 404)
        cur.execute("""SELECT codigo, descripcion, destinatario, estado, actualizado
                         FROM envios WHERE unidad_id = %s ORDER BY actualizado DESC""", (uid,))
        envios = cur.fetchall()
    datos = con_posicion([fila])[0]
    datos["envios"] = envios
    return jsonify(datos)


@app.get("/api/unidades/<int:uid>/historial")
def historial(uid):
    limite = max(1, min(request.args.get("limite", 50, type=int), 500))
    with cursor() as cur:
        cur.execute("""SELECT lat, lng, velocidad, registrado FROM posiciones
                        WHERE unidad_id = %s ORDER BY registrado DESC LIMIT %s""", (uid, limite))
        return jsonify(cur.fetchall())


@app.get("/api/envios")
def envios():
    estado = request.args.get("estado") or None
    unidad_id = request.args.get("unidad", type=int)
    if estado and estado not in ESTADOS_ENVIO:
        return error(f"Estado inválido. Use: {', '.join(ESTADOS_ENVIO)}", 400)
    with cursor() as cur:
        cur.execute("""
            SELECT e.id, e.codigo, e.descripcion, e.destinatario, e.direccion_destino,
                   e.estado, e.creado, e.actualizado, e.unidad_id, u.placa
              FROM envios e LEFT JOIN unidades u ON u.id = e.unidad_id
             WHERE (%(estado)s::text IS NULL OR e.estado = %(estado)s)
               AND (%(unidad)s::int  IS NULL OR e.unidad_id = %(unidad)s)
             ORDER BY e.actualizado DESC, e.id DESC
             LIMIT 200""", {"estado": estado, "unidad": unidad_id})
        return jsonify(cur.fetchall())


@app.get("/api/envios/<codigo>")
def envio(codigo):
    with cursor() as cur:
        cur.execute("""
            SELECT e.*, u.placa, u.conductor, r.nombre AS ruta
              FROM envios e
              LEFT JOIN unidades u ON u.id = e.unidad_id
              LEFT JOIN rutas r ON r.id = u.ruta_id
             WHERE UPPER(e.codigo) = UPPER(%s)""", (codigo.strip(),))
        fila = cur.fetchone()
    if not fila:
        return error("No existe un envío con ese código", 404)
    if fila["unidad_id"]:
        fila["posicion"] = posiciones_en_cache([fila["unidad_id"]]).get(fila["unidad_id"])
    return jsonify(fila)


@app.post("/api/envios")
def crear_envio():
    datos = request.get_json(silent=True) or {}
    descripcion = str(datos.get("descripcion", "")).strip()
    destinatario = str(datos.get("destinatario", "")).strip()
    if not descripcion or not destinatario:
        return error("'descripcion' y 'destinatario' son obligatorios", 400)
    if len(descripcion) > 200 or len(destinatario) > 200:
        return error("Máximo 200 caracteres por campo", 400)
    try:
        with cursor() as cur:
            cur.execute("""
                INSERT INTO envios (descripcion, destinatario, direccion_destino, unidad_id)
                VALUES (%s, %s, %s, %s) RETURNING *""",
                (descripcion, destinatario,
                 (str(datos.get("direccion_destino") or "").strip() or None),
                 datos.get("unidad_id")))
            return jsonify(cur.fetchone()), 201
    except psycopg2.errors.ForeignKeyViolation:
        return error("La unidad indicada no existe", 400)
    except (psycopg2.errors.InvalidTextRepresentation, psycopg2.errors.DatatypeMismatch):
        return error("'unidad_id' debe ser un número", 400)


@app.patch("/api/envios/<codigo>")
def cambiar_estado(codigo):
    estado = (request.get_json(silent=True) or {}).get("estado")
    if estado not in ESTADOS_ENVIO:
        return error(f"Estado inválido. Use: {', '.join(ESTADOS_ENVIO)}", 400)
    with cursor() as cur:
        cur.execute("""UPDATE envios SET estado = %s, actualizado = now()
                        WHERE UPPER(codigo) = UPPER(%s) RETURNING *""", (estado, codigo))
        fila = cur.fetchone()
    if not fila:
        return error("No existe un envío con ese código", 404)
    return jsonify(fila)


if __name__ == "__main__":  # solo para desarrollo; en Docker se usa gunicorn
    app.run(host="0.0.0.0", port=int(os.getenv("API_PORT", "5000")), debug=True)
