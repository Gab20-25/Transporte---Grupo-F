# Seguimiento de Transporte · Proyecto Semestral · Grupo F

**Curso:** Redes de Computadoras (8410) · Universidad Tecnológica de Panamá · Grupo 1GS131  
**Facilitador:** Isacio Tamayo · **Tema 8:** Seguimiento de transporte

## Integrantes

| Integrante | Aporte principal |
|------------|------------------|
| Estibaliz Salazar | Bastión, SSH, balanceador, monitoreo y documentación |
| Gabriel Ah Chu | Diseño de red, aplicación (web, API, simulador GPS y base de datos), red en Docker con las 5 subredes y DNS interno |
| Austin Bernal | Presentación del proyecto y evidencia de acceso SSH al bastión |
| Samuel El Zaghir | Pruebas de conectividad, balanceo de carga, DNS, monitoreo, captura de tráfico y acceso SSH al bastión |
| Anthony Castillo | Despliegue y verificación del stack y documentación del informe final |
| Benjamin Irvin | Mejora de la documentación de instalación y despliegue: requisitos, configuración, verificación y solución de problemas |

## Qué es

Una aplicación que muestra en un mapa dónde están las unidades de transporte y en qué estado va cada envío (la posición se simula en tiempo real). Lo importante del proyecto es la **infraestructura de red**: segmentación en cinco subredes, DNS interno, acceso administrativo por bastión, balanceo y monitoreo.

## Arquitectura en una mirada

Red base privada **10.8.0.0/24**, dividida con VLSM en 5 subredes:

| Zona | Subred | VLAN | ¿Sale a internet? |
|------|--------|------|-------------------|
| DMZ | 10.8.0.64/29 | 10 | Sí (única zona pública) |
| Frontend | 10.8.0.32/28 | 20 | Sí |
| Backend | 10.8.0.0/27 | 30 | No (red interna) |
| Base de datos | 10.8.0.72/29 | 40 | No (red interna) |
| Gestión | 10.8.0.48/28 | 50 | No (red interna) |

Diagrama completo, flujos, tabla de IP y justificación de decisiones: **[docs/ARQUITECTURA.md](docs/ARQUITECTURA.md)**.

## Puertos

| Puerto | Servicio | Exposición |
|--------|----------|------------|
| 443 | Balanceador nginx (TLS) | **Público** |
| 2222 | Bastión SSH (solo llave) | **Público**, único acceso administrativo |
| 80 | web1, web2 | Interno |
| 5000 | api1, api2 | Interno |
| 5432 | PostgreSQL | Interno, **nunca** publicado |
| 6379 | Redis | Interno |
| 53 | DNS (dnsmasq) | Interno |
| 19999 | Netdata | Interno; se consulta por túnel SSH a través del bastión |

## Despliegue rápido

Requiere Docker con Compose v2. Los pasos completos, las instrucciones para PowerShell/macOS/Linux, las verificaciones y la solución de problemas están en el **[Manual de despliegue](docs/MANUAL_DESPLIEGUE.md)**.

En PowerShell:

```powershell
git clone https://github.com/Gab20-25/Transporte---Grupo-F.git
cd Transporte---Grupo-F
Copy-Item secrets\db_password.txt.example secrets\db_password.txt
# Edita secrets\db_password.txt y reemplaza la contraseña de ejemplo.
docker compose up -d --build
```

En macOS/Linux, sustituye el comando de copia por `cp secrets/db_password.txt.example secrets/db_password.txt`. Después abre **https://localhost**. El certificado autofirmado genera una advertencia esperada en este entorno de demostración.

Para ejecutar solo la aplicación local, sin la topología completa de redes, consulta [README_APP.md](README_APP.md).

## Qué cumple el proyecto

- [x] Base de datos en red interna, sin puertos publicados
- [x] SSH por llave, sin contraseña (el bastión rechaza contraseñas)
- [x] Bastión dual-homed (DMZ + Gestión) como única entrada administrativa
- [x] DNS interno propio (dnsmasq, zona `transporte.lan`)
- [x] Frontend y backend con 2 réplicas cada uno, balanceados
- [x] Monitoreo con Netdata y tcpdump
- [x] Sin credenciales en el código (Docker secrets)
- [x] README y manual de despliegue

## Contenido del repositorio

| Carpeta o archivo | Qué contiene |
|-------------------|--------------|
| `docker-compose.yml` | Stack completo con las 5 redes (Punto 2 al 5) |
| `docker-compose.dev.yml` | Solo la aplicación, para probarla sin las redes |
| `web/`, `api/`, `simulador/`, `db/` | Aplicación (Punto 1) |
| `entrega/` | Presentación integral del proyecto |
| `dns/` | dnsmasq y la zona `transporte.lan` |
| `balanceador/` | nginx con TLS en la DMZ (Punto 5) |
| `bastion/` | Bastión y equipo interno con SSH por llave (Punto 3) |
| `herramientas/` | Utilidades (generador de rutas, imagen de tcpdump) |
| `secrets/` | Plantilla del secreto; el archivo real nunca se sube |
| `Anexos/` | Capturas de evidencia |
| `README_APP.md`, `README_RED.md` | Detalle del Punto 1 y del Punto 2 |
