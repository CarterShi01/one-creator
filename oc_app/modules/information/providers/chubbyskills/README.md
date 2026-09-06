# chubbyskills provider bundle

`upstream/` is a pinned third-party tool source consumed by the ContentIngress
adapter. OC business routing and policy remain in `oc_app/modules/information`
and are decided by InfoInteractionOfficer;
this directory owns only the upstream version and external runtime metadata.

`OC_SKILLS_DIR` may override the checkout path at deployment time.
