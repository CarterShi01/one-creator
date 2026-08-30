#!/bin/sh
# Certbot webroot renewals do not reload nginx by themselves. Install this as
# /etc/letsencrypt/renewal-hooks/deploy/oc-omnigent-reload-nginx on the Beijing
# ingress host so a renewed certificate is picked up atomically.
set -eu

/usr/sbin/nginx -t
/usr/bin/systemctl reload nginx
