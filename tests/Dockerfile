# Sinov uchun: systemd bilan ishlaydigan toza Ubuntu server
ARG VER=24.04
FROM ubuntu:${VER}
ENV container=docker DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y systemd systemd-sysv dbus curl ca-certificates iproute2 sudo openssl && apt-get clean
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
