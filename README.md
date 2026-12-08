# langfuse-apim-foundry

Trace LLM calls through Azure API Management and AI Foundry into Langfuse, on a
local kind cluster. It uses simulators, so no Azure account is needed.

This repository holds only the wiring between three projects:

- [langfuse](https://github.com/nickromney/langfuse): a Helm chart for Langfuse
- [apim-simulator](https://github.com/nickromney/apim-simulator): stands in for API Management
- [aifoundry-simulator](https://github.com/nickromney/aifoundry-simulator): stands in for AI Foundry

```mermaid
flowchart LR
  demo["demo app"] -->|"1. model call"| apim["APIM simulator"]
  apim -->|"gateway identity"| foundry["Foundry simulator"]
  demo -->|"2. trace, no credential"| otel["OTel collector"]
  otel -->|"service account token"| apim
  apim -->|"Langfuse key"| langfuse["Langfuse"]
```

Everything goes through the gateway. The demo and the collector prove who they
are with Kubernetes service account tokens. Only the gateway holds a Langfuse
key, and nothing holds a Foundry key.

## Run it

You need Docker with about 6 GB of memory free, and kind, kubectl, Helm,
Python 3, OpenSSL and make.

```sh
make e2e
```

This creates a cluster, builds the images, installs everything and runs the
checks. To see the trace in Langfuse, run this and sign in with the details it
prints:

```sh
make ui
```

Delete the cluster when you are done:

```sh
make down
```

`make help` lists every command. The scripts use their own kubeconfig in
`.kube/`, so they cannot touch your other clusters.

## What the checks prove

`make verify` makes one model call and checks that:

- its trace reaches Langfuse, with Foundry's token counts and the gateway's request ID
- the gateway refuses a missing token, a token for the wrong API, and the wrong caller
- the demo cannot reach Foundry or Langfuse directly
- Foundry refuses API keys
- the demo and collector namespaces hold no Secret

Evidence is kept in `.evidence/`.

## What they do not prove

- **Entra ID.** Service account tokens have no `oid`, `tid` or `roles` claims, so
  the gateway policies check the issuer, audience and `sub` instead.
- **Azure networking, capacity or cost.** Langfuse has no price for the simulated
  model, so it shows tokens but no cost.
- **Model quality.** The Foundry simulator echoes prompts; no model runs.

## Change it

| File | Holds |
| --- | --- |
| [`versions.env`](versions.env) | The pinned version of each project |
| [`config/policies`](config/policies) | The gateway's APIM policies |
| [`config/apim.json`](config/apim.json), [`config/foundry.json`](config/foundry.json) | Simulator settings |
| [`deploy`](deploy) | Kubernetes manifests and Langfuse chart values |
| [`app`](app) | The demo, and the probe that tries what should be refused |

To use local checkouts in place of the pinned versions:

```sh
APIM_SIMULATOR_SRC=../apim-simulator AIFOUNDRY_SIMULATOR_SRC=../aifoundry-simulator make images
LANGFUSE_CHART=../langfuse/chart/langfuse-stack make install
make verify
```

Run `make lint test` before committing. It needs shellcheck and yamllint, but no cluster.
