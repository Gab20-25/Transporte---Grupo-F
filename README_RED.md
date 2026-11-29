# Punto 2 · Red en Docker y DNS interno (Grupo F)

`docker-compose.yml` implementa en Docker la red diseñada en el Avance 1: las mismas 5 subredes VLSM, los mismos gateways y las IP de la tabla, más un DNS interno con **dnsmasq** (zona `transporte.lan`).

## Levantarlo

```powershell
copy secrets\db_password.txt.example secrets\db_password.txt   # si no existe
docker compose -f docker-compose.dev.yml down -v                # apaga la versión de prueba
docker compose up -d --build
```

La app queda en https://localhost (balanceador del punto 5, puerto 443; el certificado es autofirmado).

## Redes

| Red Docker | Zona (VLAN) | Subred | Gateway | Interna | Puente en el host |
|------------|-------------|--------|---------|---------|-------------------|
| `tr-dmz` | Zona pública (10) | 10.8.0.64/29 | 10.8.0.65 | no | `br-dmz` |
| `tr-frontend` | Frontend (20) | 10.8.0.32/28 | 10.8.0.33 | no | `br-front` |
| `tr-backend` | Backend (30) | 10.8.0.0/27 | 10.8.0.1 | **sí** | `br-back` |
| `tr-data` | Base de datos (40) | 10.8.0.72/29 | 10.8.0.73 | **sí** | `br-data` |
| `tr-mgmt` | Gestión (50) | 10.8.0.48/28 | 10.8.0.49 | **sí** | `br-mgmt` |

"Interna" = `internal: true`: esa red no tiene salida a internet ni se puede publicar a ella ningún puerto.

## IP de cada contenedor

| Contenedor | Nombre DNS | Frontend | Backend | Base de datos | DMZ | Gestión |
|------------|-----------|----------|---------|---------------|-----|---------|
| web1 | web1 / web.transporte.lan | **10.8.0.34** | 10.8.0.10 | — | — | — |
| web2 | web2 / web.transporte.lan | **10.8.0.35** | 10.8.0.11 | — | — | — |
| api1 | api1 / api.transporte.lan | — | **10.8.0.2** | 10.8.0.75 | — | — |
| api2 | api2 / api.transporte.lan | — | **10.8.0.3** | 10.8.0.76 | — | — |
| simulador | simulador.transporte.lan | — | **10.8.0.4** | 10.8.0.77 | — | — |
| redis | redis.transporte.lan | — | **10.8.0.5** | — | — | — |
| db | db.transporte.lan | — | — | **10.8.0.74** | — | — |
| dns | dns.transporte.lan | 10.8.0.46 | 10.8.0.30 | — | 10.8.0.70 | **10.8.0.52** |
| balanceador | balanceador.transporte.lan | 10.8.0.36 | — | — | **10.8.0.66** | — |
| bastion | bastion / bastion-int | — | — | — | **10.8.0.67** | **10.8.0.50** |
| netdata | netdata.transporte.lan | — | — | — | — | **10.8.0.51** |
| interno | interno.transporte.lan | — | — | — | — | **10.8.0.53** |

En **negrita**, la IP del Avance 1. Las demás son las patas extra que reemplazan al router (ver decisiones). Las filas del balanceador, el bastión, Netdata e interno corresponden a los puntos 3, 4 y 5 (ver docs/ARQUITECTURA.md).

## Decisiones (para la documentación técnica)

1. **En Docker no hay router ni ACL entre redes.** Dos contenedores solo se hablan si comparten una red, así que el ACL 140 se reemplaza por *a qué redes se conecta cada contenedor*:
   - la API y el simulador tienen una pata en `tr-data`: son los únicos que llegan a PostgreSQL;
   - la web tiene una pata en `tr-backend`, que equivale a la ruta Frontend → Backend del Avance 1, pero **no** está en `tr-data`;
   - Redis y PostgreSQL tienen una sola red y ningún puerto publicado.
2. **DNS propio en una zona propia (`transporte.lan`).** Los servicios se buscan como `db.transporte.lan`, `api.transporte.lan`, etc. El DNS interno de Docker no conoce esa zona, así que la consulta siempre llega a dnsmasq, y eso se ve en sus logs.
3. **El DNS tiene una pata en cada zona que lo consulta** (.52 en Gestión es la principal). Sin router, es la única forma de que lo alcancen todas las zonas. No está en `tr-data`, porque PostgreSQL no necesita resolver nombres.
4. **Balanceo por DNS.** `api.transporte.lan` devuelve 10.8.0.2 y 10.8.0.3, y el nginx de la web reparte entre los dos. Lo mismo pasa con `web.transporte.lan` para el balanceador del punto 5.
5. **Réplicas como servicios separados** (`api1`/`api2`, `web1`/`web2`). Así cada una conserva la IP fija del Avance 1, cosa que `deploy.replicas` no permite.
6. **Gateway definido en cada red.** Docker usaría por defecto la primera IP; se fija el gateway de la tabla (por ejemplo, .33 en Frontend).
7. **Puentes con nombre** (`br-back`, `br-data`…). Identifican cada red en el host. En Docker Desktop los puentes viven dentro de la máquina virtual, por eso en el punto 4 se captura con un contenedor que comparte la red del servicio (ver docs/MANUAL_DESPLIEGUE.md).

## Evidencia para el Avance 2 (capturas)

Todos los comandos se ejecutan en PowerShell dentro de `transporte-app`.

**1. Las subredes existen con su rango y gateway:**
```powershell
docker network ls --filter name=tr-
docker network inspect tr-backend --format "{{.Name}} {{(index .IPAM.Config 0).Subnet}} gw={{(index .IPAM.Config 0).Gateway}} interna={{.Internal}}"
```

**2. Cada contenedor está en su subred:**
```powershell
docker compose ps
docker network inspect tr-data --format "{{range .Containers}}{{.Name}} {{.IPv4Address}}{{println}}{{end}}"
```

**3. El DNS interno resuelve los nombres:**
```powershell
docker compose exec web1 nslookup api.transporte.lan
docker compose exec api1 python -c "import socket; print(socket.gethostbyname_ex('db.transporte.lan'))"
docker compose exec dns dig @127.0.0.1 -x 10.8.0.74 +short
docker compose logs dns --tail 20
```
Se espera que `api.transporte.lan` dé 10.8.0.2 y 10.8.0.3, `db` dé 10.8.0.74, y que la búsqueda inversa devuelva `db.transporte.lan.`. En los logs del DNS se ven las consultas que llegan desde 10.8.0.x.

**4. La segmentación funciona:**
```powershell
# Permitido: la API llega a PostgreSQL
docker compose exec api1 python -c "import socket; socket.create_connection(('db.transporte.lan',5432),3); print('api1 -> BD: OK')"
# Bloqueado: la web NO llega a PostgreSQL (debe dar timeout)
docker compose exec web1 wget -T 3 -qO- http://10.8.0.74:5432
# Bloqueado: el Backend no sale a internet
docker compose exec api1 python -c "import urllib.request; urllib.request.urlopen('http://1.1.1.1', timeout=3)"
```

**5. Las dos API responden (balanceo por DNS):**
```powershell
docker compose exec web1 sh -c "for i in 1 2 3 4 5 6; do wget -qO- http://localhost/api/health; echo; done"
```
El campo `servidor` alterna entre `api1` y `api2`. En la web también se ve arriba, en "API".

## Probado

Estas comprobaciones se hicieron primero con imágenes mínimas de prueba. Después se levantó el stack completo con las imágenes reales en Docker Desktop (Windows) y se verificaron el DNS, el balanceo, el bastión y el monitoreo (ver Anexos A11 a A20).

- Se crean las 5 redes con su subred, su gateway y su modo interno correctos.
- dnsmasq responde por la vía real: el contenedor consulta al DNS de Docker y este reenvía a dnsmasq.
- web1/web2 → api:5000 conecta.
- api → db:5432 y api → redis:6379 conectan.
- web1/web2/redis → db queda bloqueado.
- web → Gestión queda bloqueado.
- El Backend no sale a internet.
- El puerto 443 del host llega al balanceador, que reparte entre web1 y web2.

El stack completo con las imágenes reales (Postgres, Redis, nginx, Python) se levantó y probó en Docker Desktop.

