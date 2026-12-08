# langfuse-apim-foundry

Wiring only: fix a simulator or chart bug in its own repository, then move the
pin in `versions.env`.

Run `make lint test` for offline checks and `make e2e` for the live proof.
All model and trace traffic goes through the gateway; keep credentials out of
the `demo` and `observability` namespaces. Do not commit `.evidence/`.
