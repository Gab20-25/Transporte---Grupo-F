# Manual de despliegue · Seguimiento de Transporte (Grupo F)

Guía paso a paso para levantar el proyecto completo desde cero.

## 1. Requisitos

- **Docker Desktop** (Windows/macOS) o Docker Engine con el plugin Compose v2 (Linux).
- **Git** y el cliente **OpenSSH** (viene con Windows 10/11, macOS y Linux).
- Puertos libres en el equipo: **443** y **2222**.
- Internet en la primera construcción (descarga de imágenes).

Los comandos están en PowerShell. En Linux o macOS se usan `cp` en vez de `copy` y `~/.ssh` en vez de `$HOME\.ssh`.

## 2. Clonar el repositorio

```powershell
git clone https://github.com/Gab20-25/Transporte---Grupo-F.git
cd Transporte---Grupo-F
```

## 3. Secretos y variables

La contraseña de PostgreSQL **no está en el código ni en el repositorio**. Se entrega como secreto de Docker desde un archivo local que el `.gitignore` excluye:

```powershell
copy secrets\db_password.txt.example secrets\db_password.txt
```

Edite `secrets\db_password.txt` y ponga la contraseña que quiera **antes de la primera ejecución**. Si la cambia después de haber creado la base de datos, PostgreSQL no la actualiza; en ese caso hay que borrar el volumen (`docker compose down -v`, ver sección 9).

El resto de variables (usuario, nombre de la base, hosts) ya están en `docker-compose.yml` y usan los nombres del DNS interno (`db.transporte.lan`, `redis.transporte.lan`).

## 4. Llave SSH para el bastión

El bastión solo acepta autenticación por llave. Cada persona genera la suya:

```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\transporte_ed25519 -C "nombre-del-integrante"
```

Deje la *passphrase* vacía (Enter dos veces) para entrar sin contraseña. Después agregue la llave **pública** a `bastion\authorized_keys` (una llave por línea; la privada nunca se sube):

```powershell
Add-Content bastion\authorized_keys (Get-Content $HOME\.ssh\transporte_ed25519.pub)
```

Si el archivo ya trae llaves de otros integrantes, la suya queda en una línea nueva al final. Si cambia este archivo con el stack ya levantado, hay que reconstruir los contenedores SSH:

```powershell
docker compose up -d --build bastion interno
```

Para conectarse con un nombre corto, agregue esto a `$HOME\.ssh\config`:


## 5. Levantar el stack

```powershell
docker compose up -d --build
docker compose ps
```

La primera vez tarda varios minutos (descarga imágenes y construye `dns`, `web`, `api`, `simulador`, `balanceador` y `bastion`). Deben quedar 12 contenedores: `dns`, `db`, `redis`, `api1`, `api2`, `simulador`, `web1`, `web2`, `balanceador`, `bastion`, `interno` y `netdata`. Los que tienen healthcheck deben decir `healthy`.

## 6. Verificar

**Aplicación.** Abra **https://localhost**. El navegador avisa del certificado autofirmado: *Avanzadas → Continuar*. Debe verse el mapa con las unidades en movimiento.

**Balanceo entre webs y APIs.**

```powershell
1..20 | % { (curl.exe -sk https://localhost/servidor | ConvertFrom-Json).web } | Group-Object | Select-Object Name, Count
1..6 | % { curl.exe -skI https://localhost/api/health | Select-String "X-Servido-Por" }
```

Debe repartirse entre `web1` y `web2` (casi 10 y 10) y entre `api1` y `api2`.

**Tolerancia a fallos.**

```powershell
docker compose stop web1
1..6 | % { curl.exe -sk https://localhost/servidor }
docker compose start web1
```

Con `web1` apagado todas las respuestas deben venir de `web2`.

**DNS interno.**

```powershell
docker compose exec dns dig '@127.0.0.1' +short web.transporte.lan
```

Debe devolver las IP de web1 y web2 (`10.8.0.34` y `10.8.0.35`).

**La base de datos no está expuesta.** `docker compose ps` no debe mostrar ningún puerto publicado para `db`, y `docker port transporte-db-1` no devuelve nada.

## 7. Acceso administrativo por el bastión

```powershell
ssh bastion-grupof          # entra al bastión sin contraseña
ssh interno-grupof          # salta al equipo interno a través del bastión
```

Dentro del bastión, `ip -4 addr | grep inet` muestra sus dos patas (`10.8.0.50` en Gestión y `10.8.0.67` en la DMZ).

Pruebas de que no hay otra entrada:

```powershell
ssh -o ConnectTimeout=5 -i $HOME\.ssh\transporte_ed25519 admin@10.8.0.53    # debe dar timeout
ssh -o PreferredAuthentications=password -o PubkeyAuthentication=no -p 2222 admin@localhost    # Permission denied (publickey)
```

## 8. Monitoreo

**Netdata** no publica puertos; se consulta con un túnel SSH a través del bastión:

```powershell
ssh -N -L 19999:netdata.transporte.lan:19999 bastion-grupof
```

Deje esa ventana abierta y abra **http://localhost:19999**. Las gráficas por contenedor están en *Containers & VMs → Cgroups → Network → Traffic*.

**tcpdump.** Se usa un contenedor desechable que comparte la red del contenedor a observar. Construcción (una vez):

```powershell
docker build -t tcpdump-grupof herramientas\tcpdump
```

Quién habla con la base de datos (solo deben verse `10.8.0.75`, `.76` y `.77`):

```powershell
docker run --rm --net container:transporte-db-1 --cap-add NET_RAW --cap-add NET_ADMIN tcpdump-grupof -i any -nn -c 20 port 5432
```

Tráfico web → API (genere peticiones en otra ventana con `1..40 | % { curl.exe -sk https://localhost/api/resumen | Out-Null }`):

```powershell
docker run --rm --net container:transporte-api1-1 --cap-add NET_RAW --cap-add NET_ADMIN tcpdump-grupof -i eth0 -nn -c 20 port 5000
```

## 9. Apagar y limpiar

```powershell
docker compose down        # apaga y conserva los datos de PostgreSQL
docker compose down -v     # apaga y BORRA la base de datos (empieza de cero)
```

## 10. Solución de problemas

| Síntoma | Causa y solución |
|---------|------------------|
| `port is already allocated` (443 o 2222) | Otro programa usa ese puerto. Ciérrelo o cambie el mapeo en `docker-compose.yml` (por ejemplo `"8443:443"`). |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | Se recreó el contenedor del bastión y cambió su llave de host. Ejecute `ssh-keygen -R "[localhost]:2222"` y vuelva a entrar. |
| `Permission denied (publickey)` con su llave | Su llave pública no está en `bastion\authorized_keys` o no se reconstruyó. Agréguela y ejecute `docker compose up -d --build bastion interno`. |
| `api1` o `api2` reinician en bucle | La contraseña de `secrets\db_password.txt` no coincide con la de la base ya creada. Ejecute `docker compose down -v` y levante de nuevo. |
| El mapa carga pero sin unidades | El simulador aún arranca; espere unos segundos o revise `docker compose logs simulador`. |
| La página no abre en `https://localhost` | Verifique con `docker compose ps` que `balanceador` esté `Up` y que el puerto 443 esté publicado. |

