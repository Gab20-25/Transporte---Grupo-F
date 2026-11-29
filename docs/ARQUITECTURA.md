# Arquitectura · Seguimiento de Transporte (Grupo F)

## 1. Diagrama

```mermaid
flowchart LR
  U(["Usuario"])
  A(["Administrador"])
  subgraph DMZ["DMZ 10.8.0.64/29"]
    LB["balanceador<br/>DMZ .66 · Frontend .36"]
    BA["bastion<br/>DMZ .67 · Gestión .50"]
  end
  subgraph FE["Frontend 10.8.0.32/28"]
    W1["web1 .34"]
    W2["web2 .35"]
  end
  subgraph BE["Backend 10.8.0.0/27 (interna)"]
    API1["api1 .2"]
    API2["api2 .3"]
    SIM["simulador .4"]
    RED["redis .5"]
  end
  subgraph DT["Datos 10.8.0.72/29 (interna)"]
    DB[("db .74")]
  end
  subgraph MG["Gestión 10.8.0.48/28 (interna)"]
    INT["interno .53"]
    ND["netdata .51"]
    DNS["dns .52"]
  end
  U -- "443 TLS" --> LB
  A -- "2222 SSH" --> BA
  LB --> W1
  LB --> W2
  W1 --> API1
  W1 --> API2
  W2 --> API1
  W2 --> API2
  API1 --> RED
  API2 --> RED
  API1 --> DB
  API2 --> DB
  SIM --> RED
  SIM --> DB
  BA -- "SSH" --> INT
  BA -. "túnel 19999" .-> ND
```

Versión en imagen: [diagrama-arquitectura.png](diagrama-arquitectura.png). El DNS tiene una pata en cada zona (no se dibujan sus flechas para no saturar el esquema).

## 2. Presupuesto lógico de direcciones

Red base privada (RFC 1918): **10.8.0.0/24**, dividida con VLSM sin superposición.

| Zona | VLAN | Red | Rango útil | Broadcast | Gateway | Hosts útiles |
|------|------|-----|------------|-----------|---------|--------------|
| Backend | 30 | 10.8.0.0/27 | .1 – .30 | 10.8.0.31 | 10.8.0.1 | 30 |
| Frontend | 20 | 10.8.0.32/28 | .33 – .46 | 10.8.0.47 | 10.8.0.33 | 14 |
| Gestión | 50 | 10.8.0.48/28 | .49 – .62 | 10.8.0.63 | 10.8.0.49 | 14 |
| DMZ | 10 | 10.8.0.64/29 | .65 – .70 | 10.8.0.71 | 10.8.0.65 | 6 |
| Base de datos | 40 | 10.8.0.72/29 | .73 – .78 | 10.8.0.79 | 10.8.0.73 | 6 |

Quedan libres de 10.8.0.80 a 10.8.0.255 para crecer.

## 3. Contenedores y direcciones

| Contenedor | Zona y dirección |
|------------|------------------|
| balanceador | DMZ 10.8.0.66 · Frontend 10.8.0.36 |
| bastion | DMZ 10.8.0.67 · Gestión 10.8.0.50 |
| dns | Gestión 10.8.0.52 · DMZ 10.8.0.70 · Frontend 10.8.0.46 · Backend 10.8.0.30 |
| netdata | Gestión 10.8.0.51 |
| interno | Gestión 10.8.0.53 |
| web1 | Frontend 10.8.0.34 · Backend 10.8.0.10 |
| web2 | Frontend 10.8.0.35 · Backend 10.8.0.11 |
| api1 | Backend 10.8.0.2 · Datos 10.8.0.75 |
| api2 | Backend 10.8.0.3 · Datos 10.8.0.76 |
| simulador | Backend 10.8.0.4 · Datos 10.8.0.77 |
| redis | Backend 10.8.0.5 |
| db | Datos 10.8.0.74 |

Los nombres se resuelven con el DNS propio (zona `transporte.lan`): por ejemplo `web.transporte.lan` devuelve web1 y web2, y `api.transporte.lan` devuelve api1 y api2.

## 4. Flujos

**Usuario → aplicación.** El navegador entra por `https://…:443` al balanceador (DMZ). Este reparte entre web1 y web2 (Frontend). Cada web sirve la interfaz y reenvía `/api/` a `api.transporte.lan`, que devuelve api1 y api2 (Backend), y reparte entre ambas. Las APIs leen Redis (última posición) y PostgreSQL (datos e historial). El simulador escribe posiciones en Redis y en PostgreSQL.

**Administrador → infraestructura.** Solo existe una entrada: SSH al bastión (puerto 2222) con llave. Desde el bastión se salta al equipo interno (`ssh interno-grupof`) y se consulta Netdata por túnel (`ssh -L 19999:netdata.transporte.lan:19999`). Ningún servicio de Gestión publica puertos.

**Resolución de nombres.** Cada contenedor usa el dnsmasq de su propia zona (una pata del DNS en cada subred).

## 5. Puertos

| Puerto | Servicio | Exposición |
|--------|----------|------------|
| 443 | Balanceador (TLS) | Público |
| 2222 | Bastión (SSH, solo llave) | Público |
| 80 | web1, web2 | Interno |
| 5000 | api1, api2 | Interno |
| 5432 | PostgreSQL | Interno, nunca publicado |
| 6379 | Redis | Interno |
| 53 | DNS | Interno |
| 19999 | Netdata | Interno (túnel por el bastión) |

## 6. Decisiones y justificación

**Segmentación por membresía de redes.** En Docker no hay un router con ACL entre subredes, así que el aislamiento depende de a qué redes se conecta cada contenedor. El frontend no está en la red de datos, por lo que no puede llegar a PostgreSQL; solo las APIs y el simulador están en ambas redes (Backend y Datos).

**Redes internas.** Backend, Datos y Gestión usan `internal: true`: no tienen salida a internet ni puertos publicados. Solo DMZ y Frontend pueden salir.

**Balanceo en dos niveles.** El balanceador reparte entre las dos webs y estas entre las dos APIs. Así la DMZ nunca llega directo al Backend. Si una web se cae, el balanceador manda todo a la otra (probado apagando web1).

**Bastión dual-homed.** Tiene una pata en la DMZ (por donde entra) y otra en Gestión (por donde llega a los equipos internos). Solo acepta llaves (`PasswordAuthentication no`, `AllowUsers admin`) y el equipo interno no tiene puertos publicados.

**Secretos.** La contraseña de PostgreSQL se entrega con Docker secrets (`/run/secrets/db_password`) desde un archivo que está en el `.gitignore`. No hay credenciales en el código ni en el repositorio. La llave privada SSH queda en el equipo de cada integrante; en el repositorio solo se guarda la llave pública.

**Réplicas con IP fija.** web1, web2, api1 y api2 son servicios separados con IP fijas para respetar el direccionamiento del Avance 1. El reparto se hace con el `upstream` de nginx y con DNS round-robin.

**Netdata con permisos ampliados.** Para ver los contenedores necesita acceso de solo lectura a `/proc`, `/sys` y al socket de Docker, más `SYS_PTRACE` y `SYS_ADMIN`. Se acepta porque está aislado en Gestión, no publica puertos y solo se alcanza por el bastión.

## 7. Limitaciones conocidas

- El certificado TLS es autofirmado (se genera al construir la imagen). En producción se usaría una CA real.
- Redis no tiene contraseña; está protegido por estar en una red interna.
- Al recrear el contenedor del bastión se regeneran sus llaves de host; hay que ejecutar `ssh-keygen -R "[localhost]:2222"`.
- La orquestación es Docker Compose, no Swarm.
