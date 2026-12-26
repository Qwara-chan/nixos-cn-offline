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
  # Domestic binary caches first, original upstream cache as fallback.
  nix.settings.substituters = lib.mkForce [
    "https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store?priority=10"
    "https://mirrors.ustc.edu.cn/nix-channels/store?priority=20"
    "https://cache.nixos.org?priority=40"
  ];
  nix.settings.experimental-features = [ "nix-command" "flakes" ];
  nix.settings.require-sigs = true;
  nix.settings.connect-timeout = 10;
  nix.settings.download-attempts = 3;
  isoImage.edition = lib.mkForce "cn";
  isoImage.volumeID = lib.mkForce "NIXOS_CN";
  isoImage.squashfsCompression = "zstd -Xcompression-level 15";
  isoImage.storeContents = lib.mkAfter [ defaults pkgs.path ];
  environment.systemPackages = [ pkgs.noto-fonts-cjk-sans ];
  fonts.packages = [ pkgs.noto-fonts-cjk-sans ];
}
