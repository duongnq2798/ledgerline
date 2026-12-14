# Ledgerline: setup and checks in one place. POSIX make (CI runs ubuntu-24.04); needs uv.
#   git clone https://github.com/duongnq2798/ledgerline && cd ledgerline
#   make install && make test
.POSIX:

UV = uv
# make verify: empty ROUND = the newest published round. VERIFY_FLAGS=--chain also checks
# testnet netuid 697 (needs the chain extra: Linux/macOS only).
ROUND =
VERIFY_FLAGS =

help:
	@echo "make install   uv sync (all extras, as CI), check the bundled fonts, Playwright Chromium"
	@echo "make test      the full pytest suite, as CI runs it"
	@echo "make lint      ruff, as CI runs it"
	@echo "make e2e       cheater end to end on a fake chain; prints each actor's share"
	@echo "make verify    download a published round and recompute it (ROUND=135 VERIFY_FLAGS=--chain)"

# uv sync fetches a Python 3.12 itself when none is installed (pyproject: >=3.12,<3.13).
install:
	$(UV) sync --locked --all-extras
	$(UV) run python scripts/fetch_fonts.py
	@if [ "$$(uname -s)" = Linux ]; then \
		$(UV) run playwright install --with-deps chromium || $(UV) run playwright install chromium; \
	else \
		$(UV) run playwright install chromium; \
	fi

test:
	$(UV) run pytest

lint:
	$(UV) run ruff check .

e2e:
	$(UV) run pytest tests/test_cheater_e2e.py -s

verify:
	@if [ -n "$(ROUND)" ]; then \
		$(UV) run ledgerline verify --round $(ROUND) $(VERIFY_FLAGS); \
	else \
		$(UV) run ledgerline verify $(VERIFY_FLAGS); \
	fi

.PHONY: help install test lint e2e verify
