{
  description = "Home Assistant custom component: Fuffies";

  inputs.nixpkgs.url = "github:nixos/nixpkgs/nixos-unstable";

  outputs =
    { self, nixpkgs }:
    let
      forAllSystems =
        f:
        nixpkgs.lib.genAttrs [
          "x86_64-linux"
          "aarch64-linux"
        ] (system: f nixpkgs.legacyPackages.${system});
      python =
        pkgs:
        pkgs.home-assistant.python3Packages.python.withPackages (p: [
          p.pytest
          p.pytest-homeassistant-custom-component
        ]);
    in
    {
      # pkgs.home-assistant-custom-components.fuffies
      overlays.default = final: prev: {
        home-assistant-custom-components = prev.home-assistant-custom-components // {
          fuffies = final.callPackage ./nix/package.nix { };
        };
      };

      packages = forAllSystems (pkgs: {
        fuffies = pkgs.callPackage ./nix/package.nix { };
        default = self.packages.${pkgs.stdenv.hostPlatform.system}.fuffies;
      });

      # The tests run inside a real Home Assistant, against a small Fuffies with invented data.
      checks = forAllSystems (pkgs: {
        tests = pkgs.runCommand "homeassistant-fuffies-tests" { nativeBuildInputs = [ (python pkgs) ]; } ''
          cp -r ${self} source && chmod -R u+w source && cd source
          HOME=$TMPDIR python -m pytest -q -p no:cacheprovider
          touch $out
        '';
      });

      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShell {
          packages = [
            (python pkgs)
            pkgs.ruff
          ];
        };
      });

      formatter = forAllSystems (pkgs: pkgs.nixfmt);
    };
}
