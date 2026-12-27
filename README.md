# langfuse-apim-foundry

Trace LLM calls through "Azure API Management" and "AI Foundry" into Langfuse, on
a local [kind](https://kind.sigs.k8s.io/) cluster (Kubernetes in Docker). The quotes
are there because both are simulators: you need no Azure account and pay nothing.

Use it to see how a gateway, its policies and tracing fit together before you pay
for the real thing. No model runs: "AI Foundry" returns canned replies.

```sh
git clone https://github.com/nickromney/langfuse-apim-foundry.git
cd langfuse-apim-foundry
make e2e
make ui
```

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/dark.svg">
  <img src="diagrams/light.svg" alt="The demo calls the model through the gateway to AI Foundry. It then sends a trace to the OpenTelemetry collector, which forwards it through the gateway to Langfuse.">
</picture>

The gateway is the "Azure API Management" (APIM) simulator. The demo calls the model
through it, then sends a trace of that call to an OpenTelemetry collector, which
forwards it through the gateway to Langfuse.

The demo and the collector prove who they are to the gateway with Kubernetes service
account tokens. The gateway calls Foundry with its own simulated managed identity, and
Langfuse with a key that neither the demo nor the collector has.

This repository holds only the wiring between three projects:

| Project | Provides |
| --- | --- |
| [aifoundry-simulator](https://github.com/nickromney/aifoundry-simulator) | A stand-in for "AI Foundry" |
| [apim-simulator](https://github.com/nickromney/apim-simulator) | A stand-in for "Azure API Management" |
| [langfuse](https://github.com/nickromney/langfuse) | A Helm chart for Langfuse itself, which is not simulated |

## Run it

You need curl, [Docker](https://docs.docker.com/get-started/get-docker/),
[Helm](https://helm.sh/docs/intro/install/),
[kind](https://kind.sigs.k8s.io/docs/user/quick-start/#installation),
[kubectl](https://kubernetes.io/docs/tasks/tools/), make, OpenSSL,
[Python 3](https://www.python.org/downloads/) and shasum. Give Docker at least 6 GB of
memory; the cluster uses about 4 GB.

1. Check that you have them. For anything missing, this says how to get it:

   ```sh
   make prereqs
   ```

2. Create the cluster, build the images, install everything and run the checks:

   ```sh
   make e2e
   ```

3. Serve Langfuse, then open <http://localhost:3000> and sign in with the details this
   prints. The trace is called `demo`, in the `Demo` project:

   ```sh
   make ui
   ```

4. When you are done, press Ctrl+C to stop serving Langfuse, then delete the cluster:

   ```sh
   make down
   ```

The scripts use their own kubeconfig in `.kube/`, so they cannot touch your other
clusters.

## What the checks prove

`make verify` makes one model call, which Langfuse calls a generation, then tries things that should be refused:

```text
PASS Langfuse holds one generation
PASS its token counts match Foundry's
PASS it carries the gateway's request ID
PASS gateway answers 401: models_no_token
PASS gateway answers 401: models_wrong_audience
PASS gateway answers 401: telemetry_no_token
PASS gateway answers 401: telemetry_wrong_audience
PASS gateway answers 401: telemetry_wrong_caller
PASS demo can reach the gateway
PASS demo cannot reach Foundry
PASS demo cannot reach Langfuse
PASS Foundry refuses API keys
PASS demo and collector namespaces hold no Secret
```

The results are kept in `.evidence/`.

## What they do not prove

- **Azure capacity, cost or networking.** Langfuse has no price for the simulated
  model, so it shows tokens but no cost.
- **Entra ID.** Service account tokens have no `oid`, `roles` or `tid` claims, so
  the gateway policies check the audience, issuer and `sub` instead.
- **Every APIM policy.** The simulator supports
  [a subset](https://github.com/nickromney/apim-simulator/blob/main/docs/FIDELITY-CONTRACTS.md),
  so test a policy on Azure before relying on it.
- **Model quality.** The Foundry simulator echoes prompts; no model runs.

Do not store anything you need here. Langfuse can lose its users and settings if a pod
restarts, and `make down` deletes everything.

## Commands

| Command | Does |
| --- | --- |
| `make demo` | Makes one traced model call |
| `make diagrams` | Draws the README diagram. Needs [D2](https://d2lang.com/) |
| `make down` | Deletes the cluster |
| `make e2e` | Runs `prereqs`, `up`, `images`, `install` and `verify` |
| `make help` | Lists these commands |
| `make hooks` | Installs the pre-commit and pre-push hooks. Needs [lefthook](https://lefthook.dev/) |
| `make images` | Builds and loads the demo and simulator images |
| `make install` | Installs or updates everything in the cluster |
| `make lint` | Lints the scripts, Python and YAML. Needs [ruff](https://docs.astral.sh/ruff/), [shellcheck](https://www.shellcheck.net/) and [yamllint](https://yamllint.readthedocs.io/) |
| `make lock` | Renews the demo's Python lock file. Needs [uv](https://docs.astral.sh/uv/) |
| `make prereqs` | Checks that the tools you need are installed |
| `make test` | Runs the offline tests. Needs no cluster |
| `make ui` | Serves Langfuse on port 3000 |
| `make up` | Creates the cluster |
| `make verify` | Runs the demo and checks the whole path |

## Change it

| File | Holds |
| --- | --- |
| [`app`](app) | The demo, and the probe that tries what should be refused |
| [`config/apim.json`](config/apim.json) | The gateway's APIs and backends |
| [`config/foundry.json`](config/foundry.json) | The Foundry simulator's models and sign-in rules |
| [`config/policies`](config/policies) | The gateway's APIM policies |
| [`deploy`](deploy) | Kubernetes manifests and Langfuse chart values |
| [`diagrams`](diagrams) | The README diagram |
| [`scripts`](scripts) | What each `make` command runs |
| [`tests`](tests) | The offline tests |
| [`versions.env`](versions.env) | The pinned version of each project |

After editing `config` or `deploy`, apply and check the change:

```sh
make install verify
```

After editing `app` or a simulator pin in `versions.env`, build the images first:

```sh
make images install verify
```

After editing `app/requirements.txt`, run `make lock` before you build. The image installs
only what is in `app/requirements.lock`, which holds the newest versions that were at
least 7 days old when it was made. Run it from time to time to pick up fixes.

The offline tests check that the pins are well formed and agree with each other. They do
not build or start anything, so run `make e2e` after changing a pin.

After editing `deploy/kind.yaml`, recreate the cluster with `make down e2e`. If you
change the Langfuse chart version in `versions.env`, change its SHA-256 there too.

With the cluster running, to use local checkouts in place of the pinned versions:

```sh
AIFOUNDRY_SIMULATOR_SRC=../aifoundry-simulator \
APIM_SIMULATOR_SRC=../apim-simulator \
LANGFUSE_CHART=../langfuse/chart/langfuse-stack \
  make images install verify
```

Run `make hooks` once. After that a commit lints the files it changes and a push runs
`make lint test`, which needs no cluster.

## Troubleshooting

**The trace never reaches Langfuse.** See what the gateway told the collector:

```sh
KUBECONFIG=.kube/config kubectl logs -n observability deployment/otel-collector
```

**"Unable to listen on port".** Something else is using the port. `make ui` needs
3000; `make verify` needs 13100 and 13101.

## License

[MIT](LICENSE)
