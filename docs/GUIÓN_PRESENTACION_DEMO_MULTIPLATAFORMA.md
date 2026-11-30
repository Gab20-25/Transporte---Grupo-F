# Guion de presentación y demo · Grupo F

## Windows y Cachy Linux

Actualizado el 30 de noviembre de 2026. Las diapositivas son iguales en ambos casos; solo cambia la preparación y la consola usada durante la demo.

## Elegir la computadora

| Windows | Cachy Linux |
|---|---|
| Docker Desktop debe mostrar **Engine running**. Usa PowerShell. | Docker Engine y Compose v2 deben funcionar. Usa Bash. |
| En la computadora Windows probada, el motor no arrancó por virtualización deshabilitada en el firmware. Úsala solo si ya se resolvió. | Comprueba el servicio con **systemctl is-active docker**. Si está detenido, ejecuta **sudo systemctl start docker**. |

Comprueba Docker antes del evento:

~~~powershell
docker info
docker compose version
~~~

~~~bash
systemctl is-active docker
docker info
docker compose version
~~~

## Rama, secreto y SSH

Desde la carpeta del proyecto, en ambas consolas:

~~~text
git switch aporte-austinrbg
git pull --ff-only
git status -sb
~~~

Crea el secreto local solo si falta. Escribe la contraseña de PostgreSQL en el archivo local. No la agregues a Git.

~~~powershell
if (!(Test-Path secrets\db_password.txt)) { Copy-Item secrets\db_password.txt.example secrets\db_password.txt }
~~~

~~~bash
test -f secrets/db_password.txt || cp secrets/db_password.txt.example secrets/db_password.txt
~~~

Ahora **bastion/authorized_keys** contiene dos llaves públicas, las de Estibaliz y Austin. En la computadora elegida debe estar la llave privada correspondiente. No copies llaves privadas entre equipos. Si se usará otra llave, agrega su parte pública al archivo y reconstruye el bastión antes de la presentación.

Guarda este bloque en **%USERPROFILE%\.ssh\config** en Windows o **~/.ssh/config** en Cachy. Ajusta **IdentityFile** si la llave tiene otra ubicación.

~~~sshconfig
Host bastion-grupof
    HostName localhost
    Port 2222
    User admin
    IdentityFile ~/.ssh/transporte_ed25519

Host interno-grupof
    HostName interno.transporte.lan
    User admin
    IdentityFile ~/.ssh/transporte_ed25519
    ProxyJump bastion-grupof
~~~

<!-- pagebreak -->

## Presentación oral · unos 6 minutos

- **Proyecto, 1 min:** aplicación de seguimiento con cuatro unidades sobre rutas reales de Panamá. El movimiento se simula cada 2 segundos y los envíos recorren los estados pendiente, en tránsito y entregado.
- **Aplicación, 1 min:** web con Leaflet, API Flask, simulador GPS, Redis para la última posición y PostgreSQL para el historial. Web y API tienen dos réplicas.
- **Red, 1.5 min:** VLSM divide 10.8.0.0/24 en cinco zonas. El avance también asigna 10.8.0.80/30 a la WAN. Packet Tracer aplica la segmentación con ACL 140; Docker Compose la aplica mediante redes de contenedores. La intención es similar, el mecanismo cambia.
- **Seguridad, 1.5 min:** HTTPS entra por 443 al balanceador y SSH por 2222 al bastión. PostgreSQL no publica puertos. El bastión usa llaves y la contraseña de base de datos llega como secreto.
- **Operación, 1 min:** Compose levanta doce contenedores. Nginx distribuye solicitudes; Netdata se consulta por túnel SSH y tcpdump muestra el tráfico.
- **Cierre, 30 s:** la aplicación y la infraestructura quedan documentadas en el repo y el manual.

## Preparación 15 minutos antes

1. Confirma que Docker funciona en la máquina elegida. Windows requiere **Engine running** en Docker Desktop; Cachy requiere activo el servicio Docker.
2. Actualiza la rama y prepara el secreto local como se indica en la página anterior.
3. Levanta el stack y revisa sus doce contenedores:

~~~text
docker compose up -d --build
docker compose ps
~~~

4. Comprueba **ssh bastion-grupof** y **ssh interno-grupof**.
5. Construye una vez la imagen de tcpdump:

~~~text
docker build -t tcpdump-grupof herramientas/tcpdump
~~~

6. Abre **https://localhost** y acepta el aviso del certificado autofirmado.
7. Prepara pestañas con la app, GitHub y el diagrama. Abre T1 para comandos, T2 para Netdata y T3 para tcpdump. Usa PowerShell en Windows y Bash en Cachy. Aumenta la letra de la terminal y deja abierta **Anexos** como respaldo.

<!-- pagebreak -->

## Demo en vivo · unos 5 minutos

### Aplicación y balanceo

Abre **https://localhost**, muestra las unidades y busca **ENV-00001**.

**Windows, PowerShell**

~~~powershell
1..20 | % { (curl.exe -sk https://localhost/servidor | ConvertFrom-Json).web } | Group-Object | Select-Object Name, Count
1..6 | % { curl.exe -skI https://localhost/api/health | Select-String "X-Servido-Por" }
docker compose stop web1
1..6 | % { curl.exe -sk https://localhost/servidor }
docker compose start web1
~~~

**Cachy Linux, Bash**

~~~bash
for i in {1..20}; do curl -sk https://localhost/servidor | python3 -c 'import json,sys; print(json.load(sys.stdin)["web"])'; done | sort | uniq -c
for i in {1..6}; do curl -skI https://localhost/api/health | grep -i 'X-Servido-Por'; done
docker compose stop web1
for i in {1..6}; do curl -sk https://localhost/servidor; done
docker compose start web1
~~~

Las solicitudes se reparten entre web1 y web2, y entre api1 y api2. Al detener web1, web2 continúa respondiendo.

### DNS y aislamiento de base de datos

Estos comandos funcionan en ambas consolas:

~~~text
docker compose exec dns dig @127.0.0.1 +short web.transporte.lan
docker compose exec web1 nslookup api.transporte.lan
docker port transporte-db-1
docker compose exec web1 wget -T 3 -qO- http://10.8.0.74:5432
~~~

El DNS devuelve las IP de las réplicas. La base de datos no muestra puertos publicados y la web no alcanza la red de datos.

### SSH por llave

~~~text
ssh bastion-grupof
ip -4 addr | grep inet
exit
ssh interno-grupof
exit
ssh -o PreferredAuthentications=password -o PubkeyAuthentication=no -p 2222 admin@localhost
~~~

El bastión muestra 10.8.0.67 en DMZ y 10.8.0.50 en Gestión. El último comando debe terminar con **Permission denied (publickey)**.

<!-- pagebreak -->

### Netdata y tcpdump

En T2, deja abierto el túnel y visita **http://localhost:19999**:

~~~text
ssh -N -L 19999:netdata.transporte.lan:19999 bastion-grupof
~~~

En T3, captura conexiones a PostgreSQL:

~~~text
docker run --rm --net container:transporte-db-1 --cap-add NET_RAW --cap-add NET_ADMIN tcpdump-grupof -i any -nn -c 20 port 5432
~~~

Solo deben aparecer las API en 10.8.0.75 y 10.8.0.76, y el simulador en 10.8.0.77.

## Respuestas a preguntas frecuentes

- **¿Por qué VLSM?** Ajusta el tamaño por zona: Backend /27, Frontend y Gestión /28, DMZ y Datos /29. La WAN ocupa 10.8.0.80/30; queda libre desde 10.8.0.84.
- **¿Qué reemplaza ACL 140 en Docker?** Packet Tracer filtra con una ACL de router. Compose limita quién se comunica al conectar servicios a redes específicas.
- **¿Por qué un DNS propio?** Resuelve transporte.lan y publica las réplicas para balanceo.
- **¿Por qué bastión dual-homed?** Es el punto de entrada administrativo desde DMZ hacia Gestión. No enruta tráfico entre interfaces.
- **¿Por qué llaves SSH?** El bastión rechaza contraseñas. La llave privada permanece en el equipo; solo se versionan llaves públicas.
- **¿Para qué sirve Redis?** Guarda la posición reciente. PostgreSQL conserva el historial.
- **¿Las posiciones son GPS reales?** Son simuladas sobre rutas trazadas por calles reales de Panamá.
- **¿Por qué Compose y no Swarm?** Compose sirve para este despliegue de un solo equipo; Swarm tendría sentido entre varios servidores.
- **¿Por qué avisa el navegador?** El certificado TLS de prueba es autofirmado.

## Si algo falla durante la demo

Si un paso no responde en unos 20 segundos, muestra la captura de respaldo y continúa. Usa A11 para la app, A12a–A12c para balanceo, A14–A16b para SSH, A17a–A17b para Netdata y A18–A19 para tcpdump.

Si SSH informa **REMOTE HOST IDENTIFICATION HAS CHANGED**, ejecuta **ssh-keygen -R "[localhost]:2222"**. Si aparece **Permission denied (publickey)**, confirma que la llave privada del equipo corresponde a una llave pública autorizada. Nunca muestres ni copies la llave privada.
