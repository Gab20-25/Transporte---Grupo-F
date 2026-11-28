"""Genera db/02-rutas-calles.sql con las rutas trazadas sobre calles reales.

Consulta el servicio público OSRM (basado en OpenStreetMap) una sola vez y
guarda el recorrido en un archivo SQL que se sube al repositorio. Así la app
no necesita internet para funcionar.

Uso (desde la carpeta transporte-app, con Docker):
    docker run --rm -v "${PWD}:/app" -w /app python:3.12-alpine python herramientas/generar_rutas.py

Para cambiar o agregar rutas, editen RUTAS (el id debe existir en 01-esquema.sql)
y vuelvan a ejecutar el script.
"""
import json
import os
import sys
import urllib.request

OSRM = os.getenv("OSRM_URL", "https://router.project-osrm.org")
SALIDA = os.path.join(os.path.dirname(__file__), "..", "db", "02-rutas-calles.sql")

# id de la ruta -> puntos de paso [lat, lng] (origen, intermedios opcionales, destino)
RUTAS = {
    1: {"nombre": "R1 · UTP – Casco Viejo",
        "paso": [[9.0238, -79.5322], [8.9858, -79.5338], [8.9532, -79.5345]]},
    2: {"nombre": "R2 · Tocumen – Obarrio",
        "paso": [[9.0687, -79.3880], [9.0105, -79.4710], [8.9878, -79.5195]]},
    3: {"nombre": "R3 · Panamá Pacífico – Av. Balboa",
        "paso": [[8.9136, -79.5985], [8.9390, -79.5630], [8.9725, -79.5265]]},
}


def trazar(paso):
    coords = ";".join(f"{lng},{lat}" for lat, lng in paso)
    url = f"{OSRM}/route/v1/driving/{coords}?overview=full&geometries=geojson"
    req = urllib.request.Request(url, headers={"User-Agent": "proyecto-redes-utp/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        datos = json.load(resp)
    if datos.get("code") != "Ok" or not datos.get("routes"):
        raise RuntimeError(f"OSRM respondió: {datos.get('code')} {datos.get('message', '')}")
    ruta = datos["routes"][0]
    puntos = []
    for lng, lat in ruta["geometry"]["coordinates"]:
        p = [round(lat, 5), round(lng, 5)]
        if not puntos or puntos[-1] != p:
            puntos.append(p)
    return puntos, ruta["distance"] / 1000, ruta["duration"] / 60


def main():
    lineas = [
        "-- Generado por herramientas/generar_rutas.py (datos © OpenStreetMap, rutas con OSRM).",
        "-- Reemplaza las líneas rectas de 01-esquema.sql por recorridos sobre calles reales.",
        "",
    ]
    for rid, ruta in RUTAS.items():
        print(f"Trazando {ruta['nombre']}…", end=" ", flush=True)
        try:
            puntos, km, minutos = trazar(ruta["paso"])
        except Exception as e:  # sin internet, OSRM caído, etc.
            print(f"ERROR: {e}")
            sys.exit(1)
        print(f"{len(puntos)} puntos, {km:.1f} km, ~{minutos:.0f} min")
        lineas.append(f"UPDATE rutas SET puntos = '{json.dumps(puntos, separators=(',', ':'))}'::jsonb "
                      f"WHERE id = {rid};")
    with open(SALIDA, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lineas) + "\n")
    print(f"\nListo: {os.path.normpath(SALIDA)}")
    print("Ahora reinicien la base de datos para que lo cargue:")
    print("  docker compose -f docker-compose.dev.yml down -v")
    print("  docker compose -f docker-compose.dev.yml up -d --build")


if __name__ == "__main__":
    main()
