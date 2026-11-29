FROM nginx:1.27-alpine
RUN apk add --no-cache openssl \
 && mkdir -p /etc/nginx/certs \
 && openssl req -x509 -nodes -newkey rsa:2048 -days 365 \
    -keyout /etc/nginx/certs/balanceador.key \
    -out /etc/nginx/certs/balanceador.crt \
    -subj "/C=PA/O=UTP/CN=balanceador.transporte.lan"
COPY nginx.conf /etc/nginx/conf.d/default.conf
