FROM alpine:3.20

RUN apk add --no-cache dnsmasq bind-tools

COPY dnsmasq.conf /etc/dnsmasq.conf
COPY transporte.hosts /etc/dnsmasq.d/transporte.hosts

EXPOSE 53/udp 53/tcp
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD dig +short @127.0.0.1 dns.transporte.lan | grep -q 10.8.0.52 || exit 1

# -k = primer plano (Docker necesita que el proceso no se vaya al fondo)
CMD ["dnsmasq", "-k", "--conf-file=/etc/dnsmasq.conf"]
