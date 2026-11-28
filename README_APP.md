# Punto 1 · Aplicación de Seguimiento de Transporte (Grupo F)

La app muestra en un mapa dónde están las unidades de transporte y en qué estado va cada envío. La posición se simula en tiempo real.

## Servicios

| Carpeta | Servicio | Tecnología | Puerto interno | Subred (Avance 1) |
|---------|----------|------------|----------------|-------------------|
| `web/` | Frontend (web1, web2) | nginx + HTML/JS + Leaflet | 80 | Frontend 10.8.0.32/28 |
| `api/` | API (api1, api2) | Python Flask + gunicorn | 5000 | Backend 10.8.0.0/27 |
| `simulador/` | Simulador GPS | Python | — | Backend 10.8.0.0/27 |
| (imagen `redis:7-alpine`) | Caché de la última posición | Redis | 6379 | Backend 10.8.0.0/27 |
| `db/` | Base de datos (`01-esquema.sql` + `02-rutas-calles.sql`) | PostgreSQL 16 | 5432 | Base de datos 10.8.0.72/29 |

## Cómo funciona

1. El **simulador** mueve cada unidad por su ruta cada 2 s y guarda la posición en **Redis** (`pos:<id>`). Cada 5 ciclos la guarda también en el historial de **PostgreSQL**.
2. La **API** consulta PostgreSQL y toma de Redis la posición más reciente.
3. La **web** pide los datos a `/api/...` y su nginx los reenvía al Backend, siguiendo el flujo Frontend → Backend del Avance 1.
4. En la barra superior se ve **qué réplica de web y de API respondió**. Sirve para demostrar el balanceo en la presentación.

Los envíos cambian solos de estado:
- Cuando la unidad sale del origen, sus envíos pasan de *pendiente* a *en tránsito* y se crea un pedido nuevo.
- Cuando la unidad llega al destino, sus envíos pasan de *en tránsito* a *entregado*.

## Probar la app sola (sin las redes todavía)

```bash
cp secrets/db_password.txt.example secrets/db_password.txt   # y cambien la contraseña
docker compose -f docker-compose.dev.yml up -d --build
# abrir http://localhost:8080
```

### Rutas por calles reales (hacer una sola vez)

Al principio las rutas son líneas rectas. Para trazarlas sobre las calles (OpenStreetMap), ejecuten esto en la carpeta `transporte-app` con internet:

```bash
docker run --rm -v "${PWD}:/app" -w /app python:3.12-alpine python herramientas/generar_rutas.py
docker compose -f docker-compose.dev.yml down -v
docker compose -f docker-compose.dev.yml up -d --build
```

Se crea `db/02-rutas-calles.sql`. **Súbanlo al repositorio** para que nadie más tenga que hacerlo.

Para borrar todo y empezar de cero, incluida la base de datos: `docker compose -f docker-compose.dev.yml down -v`.

## Endpoints de la API

| Método | Ruta | Qué hace |
|--------|------|----------|
| GET | `/api/health` | Estado de la API, la BD y Redis |
| GET | `/api/resumen` | Conteo de envíos por estado y de unidades activas |
| GET | `/api/rutas` | Rutas con sus puntos |
| GET | `/api/unidades` | Unidades con su posición actual |
| GET | `/api/unidades/<id>` | Una unidad y sus envíos |
| GET | `/api/unidades/<id>/historial?limite=50` | Últimas posiciones guardadas |
| GET | `/api/envios?estado=&unidad=` | Lista de envíos, con filtros opcionales |
| GET | `/api/envios/<codigo>` | Rastrear un envío (p. ej. `ENV-00001`) |
| POST | `/api/envios` | Crear un envío: `{"descripcion","destinatario","direccion_destino","unidad_id"}` |
| PATCH | `/api/envios/<codigo>` | Cambiar estado: `{"estado":"entregado"}` |

Cada respuesta trae la cabecera `X-Servido-Por` con el nombre del contenedor que respondió.

## Variables de entorno

| Variable | Servicio | Valor por defecto | Para qué |
|----------|----------|-------------------|----------|
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` | api, simulador | `db`, `5432`, `transporte`, `transporte` | Conexión a PostgreSQL |
| `DB_PASSWORD_FILE` | api, simulador | — | Ruta del secreto (`/run/secrets/db_password`) |
| `REDIS_HOST`, `REDIS_PORT` | api, simulador | `redis`, `6379` | Conexión a Redis |
| `REDIS_PASSWORD_FILE` | api, simulador | (vacío) | Opcional, si Redis usa contraseña |
| `SIM_INTERVALO` | simulador | `2` | Segundos entre movimientos |
| `SIM_FACTOR` | simulador | `1` | 1 = velocidad real; súbanlo (p. ej. 3) para que avancen más rápido en la demo |
| `API_HOST`, `API_PORT` | web | `api`, `5000` | A dónde reenvía `/api/` |
| `DNS_RESOLVER` | web | `127.0.0.11` (DNS de Docker) | Pongan `10.8.0.52` cuando usen dnsmasq |

**No hay contraseñas en el código.** Se leen de `secrets/db_password.txt`, que está en el `.gitignore` y nunca se sube.

## Para los compañeros de los puntos 2 y 5

En Docker no hay router con ACL, así que el aislamiento depende de **a qué redes se conecta cada contenedor**:

| Servicio | Redes |
|----------|-------|
| web | frontend (+ dmz si el balanceador no tiene pata en frontend) |
| api | backend **y** datos (la API es la única que llega a la BD) |
| simulador | backend **y** datos |
| redis | backend |
| db | datos (red `internal: true`, sin puertos publicados) |

- Las réplicas (`deploy.replicas: 2`) no pueden tener IP fija. El nginx del frontend y el balanceador deben apuntar al **nombre** del servicio (`api`, `web`), y Docker o dnsmasq reparten entre las réplicas.
- El balanceador nginx de la DMZ manda `/` al servicio `web` y `/api/` al servicio `api`.
