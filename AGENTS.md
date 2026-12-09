# langfuse-apim-foundry

Wiring only: fix a simulator or chart bug in its own repository, then move the
pin in `versions.env`.

`make lint test` is the offline gate (lefthook runs it on push); `make e2e` is
the live proof. All model and trace traffic goes through the gateway; keep
credentials out of the `demo` and `observability` namespaces.
