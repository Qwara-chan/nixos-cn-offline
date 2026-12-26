{
  description = "NixOS 26.11 x86_64 offline graphical installer with mainland-aware defaults";
  inputs.nixpkgs.url = "github:NixOS/nixpkgs/a70507a5bf7d2cf17e49402ec3da4471a4d2867d";
  outputs = { self, nixpkgs }: let
    system = "x86_64-linux";
    lib = nixpkgs.lib;
    pkgs = import nixpkgs { inherit system; };
    target = desktop: bios: lib.nixosSystem {
      inherit system;
      modules = [ ./modules/cn-defaults.nix (import ./modules/target-seed.nix { inherit desktop bios; }) ];
    };
    targets = lib.concatMap (desktop: [ (target desktop false) (target desktop true) ]) [ "gnome" "plasma6" "minimal" ];
    # Prebuild actual runtime closures, not the gigantic full source/derivation closure.
    # The target-specific Nix configuration is generated on the machine by stock Calamares.
    live = lib.nixosSystem {
      inherit system;
      modules = [
        (nixpkgs + "/nixos/modules/installer/cd-dvd/installation-cd-graphical-calamares-gnome.nix")
        ./modules/live.nix
        { isoImage.storeContents = lib.mkAfter (map (t: t.config.system.build.toplevel) targets ++ [
            pkgs.stdenv pkgs.bash pkgs.coreutils pkgs.findutils pkgs.gnugrep pkgs.gnused pkgs.gawk
            pkgs.perl pkgs.python3 pkgs.gzip pkgs.xz pkgs.zstd pkgs.cpio pkgs.kmod
            pkgs.util-linux pkgs.jq pkgs.makeWrapper pkgs.patchelf pkgs.nix pkgs.systemd
            pkgs.dosfstools pkgs.e2fsprogs pkgs.btrfs-progs
          ]);
        }
      ];
    };
  in {
    packages.${system} = {
      iso = live.config.system.build.isoImage;
      default = live.config.system.build.isoImage;
      seed-gnome = (target "gnome" false).config.system.build.toplevel;
      seed-plasma6 = (target "plasma6" false).config.system.build.toplevel;
      seed-minimal = (target "minimal" false).config.system.build.toplevel;
    };
    nixosConfigurations = { installer = live; sampleGnome = target "gnome" false; samplePlasma = target "plasma6" false; sampleMinimal = target "minimal" false; };
  };
}
