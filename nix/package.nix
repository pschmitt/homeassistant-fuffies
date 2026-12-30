{
  lib,
  buildHomeAssistantComponent,
}:
let
  manifest = lib.importJSON ../custom_components/fuffies/manifest.json;
in
buildHomeAssistantComponent {
  owner = "pschmitt";
  domain = "fuffies";
  inherit (manifest) version;

  src = lib.fileset.toSource {
    root = ../.;
    fileset = ../custom_components;
  };

  meta = {
    description = "Home Assistant custom component: Fuffies";
    homepage = "https://github.com/pschmitt/homeassistant-fuffies";
    changelog = "https://github.com/pschmitt/homeassistant-fuffies/releases";
    license = lib.licenses.gpl3Plus;
    platforms = lib.platforms.linux;
  };
}
