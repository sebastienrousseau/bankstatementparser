# SPDX-FileCopyrightText: 2026 Sebastien Rousseau <sebastienrousseau@users.noreply.github.com>
# SPDX-License-Identifier: Apache-2.0 OR MIT
#
# Unix install contract. GNU make reads GNUmakefile first; the developer
# tasks come from Makefile. The launcher needs the Python package itself,
# which pip installs, in the python3 on PATH.
#
#   make install                      to /usr/local
#   make PREFIX=$HOME/.local install  per user
#   make DESTDIR=/tmp/stage install   staged, for packagers
#   make uninstall                    with the same PREFIX and DESTDIR

GNUMAKEFILE_LOADED := 1
include Makefile

PREFIX  ?= /usr/local
BINDIR  ?= $(PREFIX)/bin
MANDIR  ?= $(PREFIX)/share/man/man1
INSTALL ?= install
BUILD   ?= build

# Every program pyproject.toml puts on somebody's PATH, as name=module:function.
ENTRIES  := $(shell sed -n '/^\[tool\.poetry\.scripts\]/,/^$$/s/^\([a-z0-9-]*\) = "\(.*\)"/\1=\2/p' pyproject.toml)
PROGRAMS := $(foreach entry,$(ENTRIES),$(firstword $(subst =, ,$(entry))))

.PHONY: all install uninstall man-check

all: man ## Build the manual pages

install: all ## Install the launchers and manual pages under DESTDIR/PREFIX
	$(INSTALL) -d $(DESTDIR)$(BINDIR) $(DESTDIR)$(MANDIR) $(BUILD)/bin
	@set -e; for entry in $(ENTRIES); do \
		program=$${entry%%=*}; target=$${entry#*=}; \
		printf '%s\n' '#!/usr/bin/env python3' 'import sys' '' \
			"from $${target%%:*} import $${target#*:}" '' \
			"sys.exit($${target#*:}())" > $(BUILD)/bin/$$program; \
		$(INSTALL) -m 755 $(BUILD)/bin/$$program $(DESTDIR)$(BINDIR)/$$program; \
		$(INSTALL) -m 644 $(BUILD)/man/$$program.1 $(DESTDIR)$(MANDIR)/$$program.1; \
	done

uninstall: ## Remove what install put under DESTDIR/PREFIX
	rm -f $(foreach p,$(PROGRAMS),$(DESTDIR)$(BINDIR)/$(p) $(DESTDIR)$(MANDIR)/$(p).1)

man-check: ## Fail when an installed program has no manual page, or man complains
	rm -rf $(BUILD)/stage
	$(MAKE) --no-print-directory DESTDIR=$(BUILD)/stage install
	@set -e; for program in $(PROGRAMS); do \
		page=$(BUILD)/stage$(MANDIR)/$$program.1; \
		test -s $$page || { echo "no manual page: $$program"; exit 1; }; \
		said=$$(man --warnings -E UTF-8 -l -Tutf8 -Z $$page 2>&1 >/dev/null) || true; \
		test -z "$$said" || { echo "$$page: $$said"; exit 1; }; \
		echo "ok $$page"; \
	done
