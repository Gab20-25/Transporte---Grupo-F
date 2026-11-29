FROM alpine:3.20
RUN apk add --no-cache openssh-server bind-tools \
 && adduser -D -s /bin/sh admin \
 && echo "admin:$(head -c 32 /dev/urandom | base64)" | chpasswd \
 && mkdir -p /home/admin/.ssh
COPY authorized_keys /home/admin/.ssh/authorized_keys
COPY sshd_config /etc/ssh/sshd_config
RUN chown -R admin:admin /home/admin/.ssh \
 && chmod 700 /home/admin/.ssh \
 && chmod 600 /home/admin/.ssh/authorized_keys
EXPOSE 22
CMD ["sh", "-c", "ssh-keygen -A && exec /usr/sbin/sshd -D -e"]
