FROM nginx:1.27-alpine

# Valores por defecto; se pueden cambiar en el docker-compose.yml
ENV API_HOST=api \
    API_PORT=5000 \
    DNS_RESOLVER=127.0.0.11

COPY templates/ /etc/nginx/templates/
COPY html/ /usr/share/nginx/html/

EXPOSE 80
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD wget -qO- http://127.0.0.1/servidor >/dev/null || exit 1
