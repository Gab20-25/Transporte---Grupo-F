# Manual de despliegue · Seguimiento de Transporte (Grupo F)

Esta guía explica cómo preparar el equipo, iniciar el proyecto completo, comprobar que funciona y resolver los problemas más comunes. Para probar únicamente la aplicación sin la topología de redes, consulta [README_APP.md](../README_APP.md).

## 1. Requisitos previos

- **Docker Desktop** actualizado en Windows o macOS, o Docker Engine y el complemento **Docker Compose v2** en Linux.
- **Git** para clonar el repositorio.
- **OpenSSH** para acceder al bastión. Windows 10/11, macOS y la mayoría de distribuciones Linux lo incluyen; también puedes usar otro cliente SSH compatible.
- Puertos **443** (HTTPS) y **2222** (SSH) disponibles en el equipo.
- Conexión a Internet durante la primera ejecución para descargar imágenes y construir los contenedores.

Comprueba que Docker está iniciado y que Compose está disponible:

```text
docker --version
docker compose version
git --version
ssh -V
```

En Windows, los comandos de esta guía se ejecutan en **PowerShell**. En macOS y Linux, usa una terminal Bash. Se indican ambas variantes cuando cambia la sintaxis.

## 2. Clonar el repositorio

```bash
git clone https://github.com/Gab20-25/Transporte---Grupo-F.git
cd Transporte---Grupo-F
```

## 3. Crear el archivo local de contraseña

El repositorio incluye una plantilla, pero el archivo real de contraseña está excluido por `.gitignore` y no se debe subir.

**PowerShell:**

```powershell
Copy-Item secrets\db_password.txt.example secrets\db_password.txt
notepad secrets\db_password.txt
```

**macOS / Linux:**

```bash
cp secrets/db_password.txt.example secrets/db_password.txt
${EDITOR:-nano} secrets/db_password.txt
```

Reemplaza `cambia-esta-contrasena` por una contraseña de tu elección y guarda el archivo. No compartas ni publiques ese archivo. Puedes comprobar que Git lo ignora con:

```bash
git check-ignore secrets/db_password.txt
```

El comando debe mostrar `secrets/db_password.txt`. El usuario, nombre de la base de datos y demás parámetros del stack completo ya están configurados en `docker-compose.yml`.

> **Importante:** PostgreSQL solo lee la contraseña al inicializar un volumen de datos nuevo. Si cambias el archivo después de haber iniciado la base, la contraseña guardada en PostgreSQL no cambia automáticamente. Para un entorno de desarrollo que puedas borrar, consulta la sección [Reiniciar la base de datos](#10-apagar-y-limpiar).

## 4. Preparar una llave SSH para el bastión (opcional)

Este paso es necesario si tu llave pública aún no está en `bastion/authorized_keys`. Genera una llave Ed25519; cuando `ssh-keygen` pregunte por una frase de contraseña, puedes definir una o dejarla vacía para la demostración del curso.

**PowerShell:**

```powershell
ssh-keygen -t ed25519 -f $HOME\.ssh\transporte_ed25519 -C "nombre-del-integrante"
Get-Content $HOME\.ssh\transporte_ed25519.pub | Add-Content bastion\authorized_keys
```

**macOS / Linux:**

```bash
ssh-keygen -t ed25519 -f ~/.ssh/transporte_ed25519 -C "nombre-del-integrante"
cat ~/.ssh/transporte_ed25519.pub >> bastion/authorized_keys
```

Solo se agrega la **llave pública** (`.pub`) a `bastion/authorized_keys`. La llave privada `transporte_ed25519` debe permanecer en tu equipo y nunca subirse al repositorio. Si ya hay otras llaves en `authorized_keys`, conserva esas líneas.

Después de cambiar `authorized_keys`, reconstruye los dos contenedores SSH cuando levantes el stack:

```bash
docker compose up -d --build bastion interno
```

### Configurar nombres cortos para SSH (opcional)

Puedes conectarte sin esta configuración usando `ssh -i <ruta-a-la-llave> -p 2222 admin@localhost` para el bastión. Para saltar desde el bastión al equipo interno, configura los alias siguientes en el archivo SSH `config` de tu usuario (`$HOME\.ssh\config` en Windows o `~/.ssh/config` en macOS/Linux):

```sshconfig
Host bastion-grupof
    HostName localhost
    User admin
    Port 2222
    IdentityFile ~/.ssh/transporte_ed25519
    IdentitiesOnly yes

Host interno-grupof
    HostName interno.transporte.lan
    User admin
    IdentityFile ~/.ssh/transporte_ed25519
    IdentitiesOnly yes
    ProxyJump bastion-grupof
```

En Windows, también puedes escribir la ruta de `IdentityFile` como `C:/Users/TU_USUARIO/.ssh/transporte_ed25519`. Con los alias configurados, los comandos de conexión son `ssh bastion-grupof` y `ssh interno-grupof`.

## 5. Validar y levantar el stack

Desde la carpeta del repositorio, valida primero la configuración:

```bash
docker compose config -q
```

Si no se muestra ningún error, construye e inicia los servicios:

```bash
docker compose up -d --build
docker compose ps
```

La primera construcción puede tardar varios minutos. El stack completo contiene DNS, base de datos, Redis, dos réplicas de API, simulador, dos réplicas web, balanceador, bastión, equipo interno y Netdata. Revisa que los servicios estén iniciados; `db` y `dns` tienen comprobaciones de salud y algunos servicios esperan a que estén disponibles.

Para ver los registros si un servicio no inicia:

```bash
docker compose logs --tail=100
docker compose logs --tail=100 api1 api2
```

## 6. Verificar la aplicación y los servicios

Abre **https://localhost**. El navegador avisará que el certificado es autofirmado, porque se genera para la demostración. Acepta la excepción solo para este entorno local. Debe cargarse el mapa y, tras unos segundos, aparecerán las unidades simuladas.

Comprueba el estado de la API:

**PowerShell:**

```powershell
curl.exe -k https://localhost/api/health
```

**macOS / Linux:**

```bash
curl -k https://localhost/api/health
```

La respuesta JSON debe indicar que la API y la base de datos están disponibles. Si Redis todavía no está disponible, el servicio puede indicar estado degradado mientras la API continúa funcionando.

Para comprobar que el balanceador está distribuyendo peticiones entre las réplicas web, ejecuta en PowerShell:

```powershell
1..20 | ForEach-Object { (curl.exe -sk https://localhost/servidor | ConvertFrom-Json).web } | Group-Object | Select-Object Name, Count
```

En macOS/Linux, consulta varias veces la cabecera que identifica la réplica de API:

```bash
for i in 1 2 3 4 5 6; do curl -skI https://localhost/api/health | grep -i X-Servido-Por; done
```

Las respuestas pueden alternarse entre `web1` y `web2`, y entre `api1` y `api2`; el reparto exacto puede variar.

### Comprobar DNS y que la base de datos no se publique

```bash
docker compose exec dns dig @127.0.0.1 +short web.transporte.lan
docker compose port db 5432
```

La consulta DNS debe mostrar las direcciones `10.8.0.34` y `10.8.0.35`. El segundo comando no debe imprimir ningún puerto: PostgreSQL solo está disponible dentro de su red Docker.

### Probar tolerancia a fallos (opcional)

Detén temporalmente una réplica web, comprueba que la otra siga respondiendo y vuelve a iniciarla:

```bash
docker compose stop web1
curl -k https://localhost/api/health
docker compose start web1
```

## 7. Acceso administrativo por el bastión (opcional)

Con los alias SSH configurados en la sección 4:

```bash
ssh bastion-grupof
ssh interno-grupof
```

Sin alias, el acceso al bastión es:

```bash
ssh -i ~/.ssh/transporte_ed25519 -p 2222 admin@localhost
```

En Windows PowerShell, sustituye la ruta por `$HOME\.ssh\transporte_ed25519`. No publiques el puerto SSH de este stack en una red no confiable: está pensado para la práctica local.

## 8. Monitoreo con Netdata (opcional)

Netdata no publica un puerto en el host. Crea un túnel SSH a través del bastión:

```bash
ssh -N -L 19999:netdata.transporte.lan:19999 bastion-grupof
```

Deja esa terminal abierta y visita **http://localhost:19999**. En el menú de Netdata, las gráficas por contenedor están en *Containers & VMs → Cgroups*.

## 9. Captura de tráfico con tcpdump (opcional)

Construye una vez la imagen auxiliar desde la raíz del repositorio:

```bash
docker build -t tcpdump-grupof herramientas/tcpdump
```

Ejemplo para observar tráfico PostgreSQL dentro del contenedor de base de datos:

```bash
docker run --rm --net container:transporte-db-1 --cap-add NET_RAW --cap-add NET_ADMIN tcpdump-grupof -i any -nn -c 20 port 5432
```

El nombre del contenedor puede variar según la versión de Compose o el nombre del proyecto. Si Docker indica que no existe, obtén el nombre actual con `docker compose ps` y úsalo después de `container:`.

## 10. Apagar y limpiar

Detener y eliminar los contenedores y redes creados por Compose, conservando el volumen de la base de datos:

```bash
docker compose down
```

Borrar también el volumen y **eliminar todos los datos de PostgreSQL** (inicio desde cero):

```bash
docker compose down -v
docker compose up -d --build
```

El segundo comando es destructivo para los datos locales de la base. Úsalo solo si quieres reinicializarla, por ejemplo, después de cambiar la contraseña local.

## 11. Solución de problemas

| Síntoma | Qué revisar / cómo resolverlo |
|---|---|
| `docker compose` no se reconoce | Inicia Docker Desktop o instala Docker Compose v2; comprueba `docker compose version`. |
| `secrets/db_password.txt` no existe | Crea el archivo siguiendo la sección 3 antes de ejecutar Compose. |
| `port is already allocated` en 443 o 2222 | Cierra el programa que ocupa el puerto o cambia el puerto del host en `docker-compose.yml`, por ejemplo `8443:443` o `2223:22`. Accede luego usando el puerto modificado. |
| La página no abre en `https://localhost` | Ejecuta `docker compose ps` y `docker compose logs --tail=100 balanceador web1 web2`; confirma que el puerto 443 está libre y publicado. |
| Aviso de certificado en el navegador | Es esperado en este despliegue local: el certificado es autofirmado. No uses esta configuración como certificado público de producción. |
| `api1`/`api2` reinician o muestran error de conexión a PostgreSQL | Revisa que la contraseña local sea correcta con `docker compose logs --tail=100 db api1 api2`. Si el volumen ya existía y cambió la contraseña, consulta la sección 10 antes de borrar los datos. |
| El mapa aparece sin unidades | Espera unos segundos y revisa `docker compose logs --tail=100 simulador api1 api2`. |
| `Permission denied (publickey)` al conectar por SSH | Confirma que la llave pública esté en `bastion/authorized_keys`, que `IdentityFile` señale la llave privada y que reconstruiste `bastion` e `interno`. |
| `REMOTE HOST IDENTIFICATION HAS CHANGED` | Si recreaste el bastión local y cambió su llave de host, elimina la entrada anterior con `ssh-keygen -R "[localhost]:2222"` y vuelve a conectar. |
| DNS no devuelve direcciones | Comprueba `docker compose ps dns` y `docker compose logs --tail=100 dns`; después repite la consulta `dig` de la sección 6. |

Para obtener más contexto de cualquier servicio, ejecuta `docker compose logs -f <servicio>`; por ejemplo, `docker compose logs -f api1`.
