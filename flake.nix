{
  description = "Exile Lens — local PoB2 comparisons on Wayland";
  inputs.nixpkgs.url = "tarball+https://codeload.github.com/NixOS/nixpkgs/tar.gz/66c57d8321982360dbdfea29dc7815778ae28b97";
  outputs = { self, nixpkgs }:
    let
      system = "x86_64-linux";
      pkgs = nixpkgs.legacyPackages.${system};
      inherit (pkgs) lib;
      sources = builtins.fromJSON (builtins.readFile ./sources.json);
      python = pkgs.python3.withPackages (p: [ p.pygobject3 p.pycairo ]);
      lens = pkgs.stdenv.mkDerivation {
        pname = "exile-lens";
        version = "0.2.0";
        src = lib.fileset.toSource {
          root = ./.;
          fileset = lib.fileset.unions [
            ./Makefile ./sources.json ./exile-lens ./lens ./native ./packaging
            ./tests ./LICENSE ./NOTICE.md ./README.md ./docs
          ];
        };
        nativeBuildInputs = with pkgs; [
          pkg-config python luajit gobject-introspection wrapGAppsHook4
        ];
        buildInputs = with pkgs; [ luajit libseccomp gtk4 gtk4-layer-shell ];
        ENGINE_ARCHIVE = pkgs.fetchurl (sources.engine // { name = "pob2.tar.gz"; });
        UTF8_ARCHIVE = pkgs.fetchurl (sources.utf8 // { name = "luautf8.tar.gz"; });
        makeFlags = [ "PREFIX=$(out)" ];
        enableParallelBuilding = true;
        doCheck = true;
        checkTarget = "test";
        dontWrapGApps = true;
        preFixup = ''
          substituteInPlace "$out/lib/exile-lens/exile-lens" \
            --replace-fail /usr/bin/python ${python}/bin/python3
          substituteInPlace "$out/lib/exile-lens/lens/engine.py" \
            --replace-fail /usr/bin/wl-paste ${pkgs.wl-clipboard}/bin/wl-paste
          substituteInPlace "$out/lib/exile-lens/lens/overlay.py" \
            --replace-fail libgtk4-layer-shell.so.0 ${pkgs.gtk4-layer-shell}/lib/libgtk4-layer-shell.so.0
          wrapProgram "$out/bin/exile-lens" "''${gappsWrapperArgs[@]}"
        '';
        meta = {
          mainProgram = "exile-lens";
          platforms = [ system ];
          license = lib.licenses.gpl3Only;
        };
      };
    in {
      packages.${system}.default = lens;
      checks.${system}.default = lens;
    };
}
