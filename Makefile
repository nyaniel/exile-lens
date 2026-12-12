PREFIX ?= $(HOME)/.local
LIBDIR = $(DESTDIR)$(PREFIX)/lib/exile-lens
BINDIR = $(DESTDIR)$(PREFIX)/bin
ENGINE_ARCHIVE ?= .cache/engine.tar.gz
UTF8_ARCHIVE ?= .cache/utf8.tar.gz
PYTHON ?= python3
CFLAGS ?= -O2 -g0
NATIVE = luajit libseccomp

.PHONY: all install test unit
all: build/worker build/engine/worker.lua build/engine/craft.lua build/catalog.json

build/%/.ready: packaging/prepare.py sources.json
	mkdir -p build
	$(PYTHON) -I packaging/prepare.py $* $(if $(filter engine,$*),$(ENGINE_ARCHIVE),$(UTF8_ARCHIVE))
	touch $@

build/engine/%.lua: native/%.lua build/engine/.ready
	install -m644 $< $@

build/worker: native/host.c build/utf8/.ready
	$(CC) $(CPPFLAGS) $(CFLAGS) -std=c11 -fPIE -fstack-protector-strong -Wall -Wextra \
		$$(pkg-config --cflags $(NATIVE)) native/host.c build/utf8/lutf8lib.c \
		$(LDFLAGS) -pie -Wl,-z,relro,-z,now $$(pkg-config --libs $(NATIVE)) -o $@

unit:
	$(PYTHON) -B -m unittest discover -v -s tests -p 'test_*.py'
test: all unit build/lua-utf8.so
	env -u LUA_INIT luajit tests/bindings.lua
	$(PYTHON) -B -m unittest discover -v -s tests -p 'integration*.py'

install: all
	install -d "$(LIBDIR)/lens" "$(LIBDIR)/build" "$(LIBDIR)/docs" "$(BINDIR)"
	install -m755 exile-lens "$(LIBDIR)/"
	install -m644 LICENSE NOTICE.md README.md sources.json "$(LIBDIR)/"
	install -m644 docs/*.md "$(LIBDIR)/docs/"
	install -m644 packaging/hyprland.lua "$(LIBDIR)/docs/"
	install -m644 lens/*.py "$(LIBDIR)/lens/"
	install -m755 build/worker "$(LIBDIR)/build/"
	install -m644 build/catalog.json "$(LIBDIR)/build/"
	install -m644 build/utf8/LICENSE "$(LIBDIR)/build/LICENSE.luautf8"
	cp -R build/engine "$(LIBDIR)/build/"
	ln -sfn ../lib/exile-lens/exile-lens "$(BINDIR)/exile-lens"

build/catalog.json: packaging/catalog.lua build/engine/.ready
	cd build/engine/src && env -u LUA_INIT luajit ../../../packaging/catalog.lua > ../../catalog.tmp
	mv build/catalog.tmp $@

build/lua-utf8.so: build/utf8/.ready
	$(CC) $(CPPFLAGS) $(CFLAGS) -fPIC -shared $$(pkg-config --cflags luajit) build/utf8/lutf8lib.c $(LDFLAGS) -o $@
