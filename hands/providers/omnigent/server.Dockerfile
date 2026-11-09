FROM oc.enjoyapier.cloud/contextoctopus/mirror/omnigent-server@sha256:9a964b9eb9c60122faf4f1fbbcd8e4284029978467dd3056871828c5df5e042f

# The upstream server image remains the pinned base, while OC's reviewed
# source patches are installed from the same deterministic wheel shipped to
# managed Hosts.  This keeps Server and Host behavior on one source lock.
COPY distribution/.gen/releases/omnigent-runtime.tar.gz /tmp/omnigent-runtime.tar.gz
RUN mkdir -p /tmp/omnigent-runtime \
    && tar -xzf /tmp/omnigent-runtime.tar.gz -C /tmp/omnigent-runtime \
    && python -m pip install --no-deps --force-reinstall \
        /tmp/omnigent-runtime/payload/omnigent-*.whl \
    && rm -rf /tmp/omnigent-runtime /tmp/omnigent-runtime.tar.gz

# Compose dependency ordering applies to first creation but not to
# `docker restart` or daemon boot.  Omnigent resolves OIDC discovery during
# process construction, so wait for OC App's private backchannel instead of
# entering a crash/restart race.
COPY hands/providers/omnigent/oc_server_entrypoint.py /app/oc_server_entrypoint.py
CMD ["python", "/app/oc_server_entrypoint.py"]
