{ config, lib, pkgs, ... }:
{
  # The file is copied into the installed /etc/nixos by the installer itself.
  # Preserve normal Calamares-generated hardware, account, desktop, locale and partition choices.
  nix.settings = {
    experimental-features = [ "nix-command" "flakes" ];
    substituters = lib.mkForce [
      "https://mirrors.tuna.tsinghua.edu.cn/nix-channels/store?priority=10"
      "https://mirrors.ustc.edu.cn/nix-channels/store?priority=20"
      "https://cache.nixos.org?priority=40"
    ];
    require-sigs = true;
    connect-timeout = 10;
    download-attempts = 3;
    min-free = 2147483648;
    max-free = 8589934592;
  };
  # Use the exact embedded Nixpkgs snapshot for initial offline rebuilds.
  nix.nixPath = [ "nixpkgs=${pkgs.path}" ];
  nix.registry.nixpkgs.to = { type = "path"; path = toString pkgs.path; };
  nix.gc = { automatic = true; dates = "weekly"; options = "--delete-older-than 30d"; };
  nix.optimise = { automatic = true; dates = [ "weekly" ]; };
  boot.loader.systemd-boot.configurationLimit = lib.mkDefault 12;
  boot.loader.grub.configurationLimit = lib.mkDefault 12;
  # Minimal development utilities, no heavyweight AI toolchain or unreviewed repos.
  environment.systemPackages = with pkgs; [ git curl direnv nix-direnv ];
  programs.direnv = { enable = true; nix-direnv.enable = true; };
  hardware.enableRedistributableFirmware = lib.mkDefault true;
  i18n.supportedLocales = [ "all" ];
  fonts.packages = lib.mkIf (config.services.desktopManager.gnome.enable || config.services.desktopManager.plasma6.enable) [ pkgs.noto-fonts-cjk-sans ];
}
