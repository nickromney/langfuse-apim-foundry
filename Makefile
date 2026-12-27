SHELL := /bin/bash
.DEFAULT_GOAL := help
# Goals given together run in order, even under make -j.
.NOTPARALLEL:

# `make help` is generated from the ## comments.
.PHONY: demo diagrams down e2e help hooks images install lint lock prereqs test ui up verify

demo: ## Make one traced model call
	@./scripts/demo.sh

diagrams: ## Draw the README diagram (needs D2)
	@set -e; for theme in light dark; do \
	  d2 --layout elk --pad 10 diagrams/$$theme.d2 diagrams/$$theme.svg; \
	done

down: ## Delete the cluster
	@./scripts/down.sh

e2e: prereqs ## Run prereqs, up, images, install and verify
	@$(MAKE) --no-print-directory up
	@$(MAKE) --no-print-directory images
	@$(MAKE) --no-print-directory install
	@$(MAKE) --no-print-directory verify

help: ## Show this help
	@echo 'Trace LLM calls through simulated "Azure API Management" and "AI Foundry" into Langfuse.'
	@echo
	@echo 'New here? Run make prereqs, then make e2e, then make ui.'
	@echo
	@echo 'Targets:'
	@grep -hE '^[a-z0-9-]+:.*## ' $(MAKEFILE_LIST) | LC_ALL=C sort | \
	  awk -F ':.*## ' '{ printf "  make %-9s %s\n", $$1, $$2 }'

hooks: ## Install the pre-commit and pre-push hooks (needs lefthook)
	@lefthook install

images: ## Build and load the demo and simulator images
	@./scripts/images.sh

install: ## Install or update everything in the cluster
	@./scripts/install.sh

lint: ## Lint the scripts, Python and YAML (needs ruff, shellcheck and yamllint)
	@shellcheck -x scripts/*.sh
	@ruff check --quiet .
	@yamllint -c .yamllint.yaml .

# Newest versions at least 7 days old, so a bad release has time to be withdrawn.
lock: ## Renew app/requirements.lock from requirements.txt (needs uv)
	@UV_CUSTOM_COMPILE_COMMAND='make lock' uv pip compile --quiet --upgrade --generate-hashes \
	  --python-version 3.13 --python-platform linux \
	  --exclude-newer "$$(python3 -c 'import datetime as d; print(d.date.today() - d.timedelta(7))')" \
	  app/requirements.txt -o app/requirements.lock

prereqs: ## Check that the tools you need are installed
	@./scripts/prereqs.sh

test: ## Run the offline tests (needs no cluster)
	@python3 -m unittest discover -s tests

ui: ## Serve Langfuse on http://localhost:3000
	@./scripts/ui.sh

up: ## Create the cluster
	@./scripts/up.sh

verify: ## Run the demo and check the whole path
	@./scripts/verify.sh

.DEFAULT:
	@echo "Unknown target '$@'. Run 'make help' to list them." >&2; exit 2
