# Retired dependency inventory

The [upstream lockfile](https://github.com/ets-public/poe2-upgrade-checker/blob/1b3110949bb54b869265a5f767e06bd25fc7885c/package-lock.json) has 26 non-root entries. Each has a SHA-512 integrity field. The table lists their declared dependency edges, including optional dependencies. None is a build or runtime input of Exile Lens.

The two direct dependencies were Electron for development and packaging, and electron-updater at runtime. The second semver version was nested under the updater. A lockfile digest only identifies the package archive. The downloaded Electron runtime, publisher tools and build environment are separate inputs. See the [audit](AUDIT.md) for build scripts and non-npm components.

| Package | Version | Scope | Declared dependencies |
| --- | --- | --- | --- |
| @electron-internal/extract-zip | 1.0.6 | dev | — |
| @electron/get | 5.1.0 | dev | debug, env-paths, graceful-fs, progress, semver, sumchecker, undici |
| @types/node | 24.19.2 | dev | undici-types |
| argparse | 2.0.1 | runtime | — |
| builder-util-runtime | 9.7.0 | runtime | debug, sax |
| debug | 4.4.3 | runtime | ms |
| electron | 45.3.4 | dev | @electron-internal/extract-zip, @electron/get, @types/node |
| electron-updater | 6.8.11 | runtime | builder-util-runtime, fs-extra, js-yaml, lazy-val, lodash.escaperegexp, lodash.isequal, semver, tiny-typed-emitter |
| fs-extra | 10.1.0 | runtime | graceful-fs, jsonfile, universalify |
| jsonfile | 6.2.1 | runtime | graceful-fs, universalify |
| semver | 7.7.4 | runtime | — |
| universalify | 2.0.1 | runtime | — |
| env-paths | 3.0.0 | dev | — |
| graceful-fs | 4.2.11 | runtime | — |
| js-yaml | 4.3.2 | runtime | argparse |
| lazy-val | 1.0.5 | runtime | — |
| lodash.escaperegexp | 4.1.2 | runtime | — |
| lodash.isequal | 4.5.0 | runtime | — |
| ms | 2.1.3 | runtime | — |
| progress | 2.0.3 | dev | — |
| sax | 1.6.1 | runtime | — |
| semver | 7.8.5 | dev | — |
| sumchecker | 3.0.1 | dev | debug |
| tiny-typed-emitter | 2.1.0 | runtime | — |
| undici | 7.30.1 | dev | — |
| undici-types | 7.24.6 | dev | — |
