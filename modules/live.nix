{ config, lib, pkgs, ... }:
let
  defaults = pkgs.writeText "cn-defaults.nix" (builtins.readFile ./cn-defaults.nix);
in {
  nixpkgs.overlays = [ (final: prev: {
    calamares-nixos-extensions = prev.calamares-nixos-extensions.overrideAttrs (old: {
      nativeBuildInputs = (old.nativeBuildInputs or []) ++ [ final.python3 ];
      postInstall = (old.postInstall or "") + ''
        ${final.python3}/bin/python ${../scripts/patch-calamares.py} "$out" ${defaults}
      '';
    });
  }) ];
  # No remote substituter is required or contacted during installation.
  nix.settings.substituters = lib.mkForce [ ];
  nix.settings.flake-registry = "";
  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  nix.settings.fallback = false;
  nix.settings.require-sigs = true;
  # Pin the live Nix path to the same Nixpkgs tree included on disc.
  nix.nixPath = [ "nixpkgs=${pkgs.path}" ];
  isoImage.edition = lib.mkForce "cn-offline";
  isoImage.volumeID = lib.mkForce "NIXOS_CN_OFFLINE";
  isoImage.squashfsCompression = "zstd -Xcompression-level 15";
  isoImage.storeContents = lib.mkAfter [ defaults pkgs.path ];
  environment.systemPackages = [ pkgs.noto-fonts-cjk-sans ];
  fonts.packages = [ pkgs.noto-fonts-cjk-sans ];
}
