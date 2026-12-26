{
  description = "Unofficial NixOS 26.11 graphical installer for mainland China networks";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/a70507a5bf7d2cf17e49402ec3da4471a4d2867d";
  outputs = { self, nixpkgs }: let
    system = "x86_64-linux";
    live = nixpkgs.lib.nixosSystem {
      inherit system;
      modules = [
        (nixpkgs + "/nixos/modules/installer/cd-dvd/installation-cd-graphical-calamares-gnome.nix")
        ./modules/live.nix
      ];
    };
  in {
    packages.${system} = {
      iso = live.config.system.build.isoImage;
      default = live.config.system.build.isoImage;
    };
    nixosConfigurations.installer = live;
  };
}
