# chubbyskills provider bundle

`upstream/` is a pinned third-party tool source consumed by the ContentIngress
adapter. OC business routing and policy remain in `oc_app/modules/content_ingress`;
this directory owns only the upstream version and external component metadata.

`OC_SKILLS_DIR` may override the checkout path at deployment time.
