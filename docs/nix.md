# Nix

The flake packages the integration for NixOS. Add it to
`services.home-assistant.customComponents`:

```nix
{
  inputs.homeassistant-fuffies.url = "github:pschmitt/homeassistant-fuffies";

  # in a NixOS module
  services.home-assistant.customComponents = [
    inputs.homeassistant-fuffies.packages.${pkgs.stdenv.hostPlatform.system}.fuffies
  ];
}
```

Or apply `inputs.homeassistant-fuffies.overlays.default` and use
`pkgs.home-assistant-custom-components.fuffies`.

## Tests

The tests run inside a real Home Assistant, against a small Fuffies with
invented data:

```sh
nix develop --command python -m pytest
```
