.PHONY: help up images install demo verify ui down e2e lint test
help:
	@printf '%s\n' \
	  'e2e      Everything: up, images, install, verify' \
	  'up       Create the kind cluster' \
	  'images   Build and load the simulator and demo images' \
	  'install  Install Langfuse, the gateway, Foundry and the collector' \
	  'demo     Make one traced model call' \
	  'verify   Run the demo and check the whole path' \
	  'ui       Open Langfuse on http://localhost:3000' \
	  'down     Delete the kind cluster' \
	  'lint     Lint the scripts and YAML' \
	  'test     Run the offline tests'
up images install demo verify ui down:
	@./scripts/$@.sh
e2e:
	@$(MAKE) up && $(MAKE) images && $(MAKE) install && $(MAKE) verify
lint:
	@shellcheck -x scripts/*.sh
	@yamllint -c .yamllint.yaml deploy
test:
	@python3 -m unittest discover -s tests
