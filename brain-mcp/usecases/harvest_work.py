"""Use case: summarize harvest metadata for a WorkItem."""

import workitem_operations as OPS


def run(service, manifest):
    return OPS.harvest_summary(service, manifest)
