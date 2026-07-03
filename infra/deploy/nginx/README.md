# infra/deploy/nginx —— nginx 站点配置(模板位)

★真身在宿主 `/etc/nginx/sites-available/`(conf 含真实域名,不入 repo)。
本目录留站点 conf 的**可入库模板**(符号占位域名/IP);部署 = `cp` 到宿主 + certbot(见 `docs/remote-access.md`)。
system.yaml 的 `nginx` 组件 doctor=declared(host-only,repo 内无从检)。
