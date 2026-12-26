{ desktop, bios }: { lib, pkgs, ... }:
{
  # Build seed only. No seed account, disk UUID or hostname is shipped into the
  # installed configuration; the native GUI generates them per machine.
  system.stateVersion = "26.11";
  networking.hostName = "closure-seed";
  networking.networkmanager.enable = true;
  i18n.defaultLocale = "en_US.UTF-8";
  time.timeZone = "Asia/Shanghai";
  users.users.closureseed = { isNormalUser = true; description = "Build closure only"; extraGroups = [ "wheel" "networkmanager" ]; };
  boot.loader.systemd-boot.enable = !bios;
  boot.loader.efi.canTouchEfiVariables = !bios;
  boot.loader.grub.enable = bios;
  boot.loader.grub.device = lib.mkIf bios "/dev/vda";
  boot.loader.grub.useOSProber = bios;
  boot.initrd.availableKernelModules = [ "xhci_pci" "ahci" "nvme" "sd_mod" "virtio_pci" "virtio_blk" "virtio_scsi" "sr_mod" ];
  fileSystems."/" = { device = "/dev/disk/by-label/NIXROOT"; fsType = "ext4"; };
  fileSystems."/boot" = lib.mkIf (!bios) { device = "/dev/disk/by-label/NIXEFI"; fsType = "vfat"; };
  hardware.cpu.amd.updateMicrocode = true;
  hardware.cpu.intel.updateMicrocode = true;
  services.desktopManager.gnome.enable = desktop == "gnome";
  services.displayManager.gdm.enable = desktop == "gnome";
  services.xserver.enable = desktop == "plasma6";
  services.desktopManager.plasma6.enable = desktop == "plasma6";
  services.displayManager.sddm.enable = desktop == "plasma6";
  services.printing.enable = desktop != "minimal";
  security.rtkit.enable = desktop != "minimal";
  services.pipewire = { enable = desktop != "minimal"; alsa.enable = desktop != "minimal"; alsa.support32Bit = desktop != "minimal"; pulse.enable = desktop != "minimal"; };
  programs.firefox.enable = desktop != "minimal";
  users.users.closureseed.packages = lib.optionals (desktop == "plasma6") [ pkgs.kdePackages.kate ];
}
