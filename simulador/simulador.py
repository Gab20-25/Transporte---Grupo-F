"""Simulador GPS de las unidades de transporte (Grupo F).

Cada INTERVALO segundos mueve cada unidad activa a lo largo de su ruta (ida y
vuelta), guarda la última posición en Redis (clave pos:<id>) y, cada cierto
número de ciclos, la registra en el historial de PostgreSQL.

Ciclo de los envíos:
  * al salir del origen  -> 'pendiente'   pasa a 'en_transito' (+ se crea un pedido nuevo)
  * al llegar al destino -> 'en_transito' pasa a 'entregado'
"""
import math
import os
import random
import signal
import time
from datetime import datetime, timezone

import psycopg2
import psycopg2.extras
import redis

INTERVALO = float(os.getenv("SIM_INTERVALO", "2"))          # segundos entre ciclos
FACTOR = float(os.getenv("SIM_FACTOR", "1"))                # 1 = tiempo real; >1 acelera la demo
HISTORIAL_CADA = int(os.getenv("SIM_HISTORIAL_CADA", "5"))  # ciclos entre escrituras a la BD
RECARGAR_CADA = 30                                          # ciclos entre recargas de unidades

PEDIDOS = [
    ("Caja de repuestos", "Distribuidora Istmo"),
    ("Paquete de ropa", "Tienda La Moda"),
    ("Insumos médicos", "Clínica San Fernando"),
    ("Equipos de cómputo", "Oficinas Grupo Andino"),
    ("Material escolar", "Escuela República de Chile"),
    ("Pedido de alimentos", "Supermercado El Rey"),
]

corriendo = True


def detener(*_):
    global corriendo
    corriendo = False


signal.signal(signal.SIGTERM, detener)
signal.signal(signal.SIGINT, detener)


def log(mensaje):
    print(f"[simulador] {datetime.now():%H:%M:%S} {mensaje}", flush=True)


def leer_secreto(var_archivo, var_valor=None):
    ruta = os.getenv(var_archivo)
    if ruta:
        with open(ruta, encoding="utf-8") as f:
            return f.read().strip()
    return os.getenv(var_valor) if var_valor else None


def conectar_db():
    while corriendo:
        try:
            conn = psycopg2.connect(
                host=os.getenv("DB_HOST", "db"),
                port=int(os.getenv("DB_PORT", "5432")),
                dbname=os.getenv("DB_NAME", "transporte"),
                user=os.getenv("DB_USER", "transporte"),
                password=leer_secreto("DB_PASSWORD_FILE", "DB_PASSWORD"),
                connect_timeout=5,
            )
            conn.autocommit = True
            log("conectado a PostgreSQL")
            return conn
        except psycopg2.OperationalError as e:
            log(f"esperando la base de datos… ({str(e).strip().splitlines()[0]})")
            time.sleep(3)
    return None


def conectar_redis():
    return redis.Redis(
        host=os.getenv("REDIS_HOST", "redis"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        password=leer_secreto("REDIS_PASSWORD_FILE", "REDIS_PASSWORD"),
        decode_responses=True,
        socket_timeout=2,
        socket_connect_timeout=2,
    )


def distancia_km(a, b):
    """Distancia entre dos puntos [lat, lng] (fórmula de Haversine)."""
    lat1, lng1, lat2, lng2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = (math.sin((lat2 - lat1) / 2) ** 2
         + math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2)
    return 2 * 6371 * math.asin(math.sqrt(h))


class Recorrido:
    """Posición de una unidad sobre su ruta. Va de ida y vuelta sin parar."""

    def __init__(self, unidad_id, placa, puntos):
        self.unidad_id = unidad_id
        self.placa = placa
        self.puntos = puntos
        self.tramos = [distancia_km(puntos[i], puntos[i + 1]) for i in range(len(puntos) - 1)]
        self.total = sum(self.tramos) or 0.001
        self.avance = random.uniform(0.05, 0.6) * self.total  # cada unidad arranca en otro punto
        self.sentido = 1                                       # 1 = ida, -1 = vuelta
        self.velocidad = random.uniform(25, 45)                # km/h (tráfico de ciudad)

    def avanzar(self, segundos):
        """Mueve la unidad. Devuelve 'destino' u 'origen' si llegó a un extremo."""
        self.velocidad = min(60, max(15, self.velocidad + random.uniform(-4, 4)))
        self.avance += self.velocidad * FACTOR * segundos / 3600
        if self.avance < self.total:
            return None
        self.avance = min(self.avance - self.total, self.total)
        llego_a = "destino" if self.sentido == 1 else "origen"
        self.sentido *= -1
        return llego_a

    def posicion(self):
        recorrido = self.avance if self.sentido == 1 else self.total - self.avance
        for i, tramo in enumerate(self.tramos):
            if recorrido <= tramo or i == len(self.tramos) - 1:
                t = 0 if tramo == 0 else min(1, recorrido / tramo)
                a, b = self.puntos[i], self.puntos[i + 1]
                return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            recorrido -= tramo
        return tuple(self.puntos[-1])

    def progreso(self):
        """Porcentaje del trayecto actual (0-100)."""
        return round(100 * self.avance / self.total, 1)


def cargar_unidades(conn, actuales):
    """Agrega unidades nuevas/activas y quita las que pasaron a mantenimiento."""
    with conn.cursor() as cur:
        cur.execute("""SELECT u.id, u.placa, r.puntos FROM unidades u
                         JOIN rutas r ON r.id = u.ruta_id
                        WHERE u.estado = 'activa'""")
        filas = cur.fetchall()
    ids = {f[0] for f in filas}
    for uid in list(actuales):
        if uid not in ids:
            log(f"unidad {actuales[uid].placa} fuera de servicio")
            del actuales[uid]
    for uid, placa, puntos in filas:
        if uid not in actuales and len(puntos) >= 2:
            actuales[uid] = Recorrido(uid, placa, puntos)
            log(f"simulando unidad {placa} ({len(puntos)} puntos de ruta)")
    return actuales


def al_llegar(conn, r, extremo):
    with conn.cursor() as cur:
        if extremo == "destino":
            cur.execute("""UPDATE envios SET estado = 'entregado', actualizado = now()
                            WHERE unidad_id = %s AND estado = 'en_transito'""", (r.unidad_id,))
            log(f"{r.placa} llegó al destino: {cur.rowcount} envío(s) entregado(s)")
        else:
            cur.execute("""UPDATE envios SET estado = 'en_transito', actualizado = now()
                            WHERE unidad_id = %s AND estado = 'pendiente'""", (r.unidad_id,))
            salieron = cur.rowcount
            descripcion, destinatario = random.choice(PEDIDOS)
            cur.execute("""INSERT INTO envios (descripcion, destinatario, unidad_id)
                           VALUES (%s, %s, %s) RETURNING codigo""",
                        (descripcion, destinatario, r.unidad_id))
            log(f"{r.placa} salió del origen: {salieron} en tránsito, nuevo pedido {cur.fetchone()[0]}")


def main():
    log(f"iniciando (intervalo={INTERVALO}s, factor={FACTOR}x)")
    conn = conectar_db()
    cache = conectar_redis()
    unidades = {}
    ciclo = 0
    while corriendo and conn is not None:
        inicio = time.monotonic()
        try:
            if ciclo % RECARGAR_CADA == 0:
                cargar_unidades(conn, unidades)

            ahora = datetime.now(timezone.utc).isoformat()
            historial = []
            pipe = cache.pipeline()
            for r in unidades.values():
                extremo = r.avanzar(INTERVALO)
                lat, lng = r.posicion()
                pipe.hset(f"pos:{r.unidad_id}", mapping={
                    "lat": f"{lat:.6f}", "lng": f"{lng:.6f}",
                    "velocidad": f"{r.velocidad:.1f}", "progreso": r.progreso(),
                    "sentido": "ida" if r.sentido == 1 else "vuelta",
                    "actualizado": ahora,
                })
                pipe.expire(f"pos:{r.unidad_id}", 60)
                historial.append((r.unidad_id, lat, lng, round(r.velocidad, 1)))
                if extremo:
                    al_llegar(conn, r, extremo)
            try:
                pipe.execute()
            except redis.RedisError as e:
                log(f"Redis no disponible: {e}")

            if historial and ciclo % HISTORIAL_CADA == 0:
                with conn.cursor() as cur:
                    psycopg2.extras.execute_values(
                        cur, "INSERT INTO posiciones (unidad_id, lat, lng, velocidad) VALUES %s",
                        historial)
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as e:
            log(f"se perdió la conexión con la BD: {e}")
            try:
                conn.close()
            except Exception:
                pass
            conn = conectar_db()
        ciclo += 1
        time.sleep(max(0, INTERVALO - (time.monotonic() - inicio)))
    log("detenido")


if __name__ == "__main__":
    main()
