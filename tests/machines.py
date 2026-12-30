"""Fake machines: the exact text of lspci -mmnn, lsusb, lscpu, systemd-detect-virt and the DMI chassis type."""
import os

def dev(slot, cls, ven, did, name="Device"):
    return f'{slot} "Class [{cls}]" "Vendor [{ven}]" "{name} [{did}]" -r01 "Sub [0000]" "Sub [0000]"'

def gpu(ven, did, name="Device", cls="0300", slot="00:02.0"):
    return dev(slot, cls, ven, did, name)

INTEL, AMD = "GenuineIntel", "AuthenticAMD"
# name: (cpu, virt, chassis, [lspci lines], [lsusb lines])
MACHINES = {
    "intel_laptop": (INTEL, "none", "10", [gpu("8086", "46a6", "Alder Lake-P GT2 [Iris Xe Graphics]"), dev("00:14.3", "0280", "8086", "51f0"), dev("00:1f.3", "0401", "8086", "51c8")], ["Bus 001 Device 004: ID 8087:0033 Intel Corp. AX211 Bluetooth", "Bus 001 Device 003: ID 06cb:00bd Synaptics, Inc. "]),
    "intel_old": (INTEL, "none", "3", [gpu("8086", "0412", "Xeon E3-1200 v3 [HD Graphics 4600]")], []),
    "amd_desktop": (AMD, "none", "3", [gpu("1002", "744c", "Navi 31 [Radeon RX 7900 XTX]", slot="03:00.0"), dev("04:00.0", "0200", "10ec", "8125")], []),
    "nv_turing_desktop": (AMD, "none", "3", [gpu("10de", "1f02", "TU106 [GeForce RTX 2070]", slot="01:00.0")], []),
    "nv_new_unknown": (INTEL, "none", "3", [gpu("10de", "2f99", "Device", slot="01:00.0")], []),
    "nv_pascal": (INTEL, "none", "3", [gpu("10de", "1c03", "GP106 [GeForce GTX 1060 6GB]", slot="01:00.0")], []),
    "nv_kepler": (INTEL, "none", "3", [gpu("10de", "1184", "GK104 [GeForce GTX 770]", slot="01:00.0")], []),
    "hybrid_turing": (INTEL, "none", "10", [gpu("8086", "3e9b", "CoffeeLake-H GT2"), gpu("10de", "1f91", "TU117M [GeForce GTX 1650 Mobile]", cls="0302", slot="01:00.0")], []),
    "hybrid_amd_ada": (AMD, "none", "10", [gpu("1002", "1681", "Rembrandt", slot="05:00.0"), gpu("10de", "28e0", "AD107M [GeForce RTX 4060]", slot="01:00.0"), dev("02:00.0", "0280", "14c3", "0616")], []),
    "nv_gtx16": (INTEL, "none", "3", [gpu("10de", "2182", "TU116 [GeForce GTX 1660 Ti]", slot="01:00.0")], []),
    "nv_quadro_turing": (INTEL, "none", "3", [gpu("10de", "1eb1", "TU104GL [Quadro RTX 4000]", slot="01:00.0")], []),
    "nv_rtx30_desktop": (AMD, "none", "3", [gpu("10de", "2204", "GA102 [GeForce RTX 3090]", slot="01:00.0")], []),
    "nv_rtx40_desktop": (AMD, "none", "3", [gpu("10de", "2684", "AD102 [GeForce RTX 4090]", slot="01:00.0")], []),
    "nv_rtx50_desktop": (AMD, "none", "3", [gpu("10de", "2b85", "GB202 [GeForce RTX 5090]", slot="01:00.0")], []),
    "nv_pascal_unlisted": (INTEL, "none", "3", [gpu("10de", "1c9f", "Device", slot="01:00.0")], []),
    "nv_fermi": (INTEL, "none", "3", [gpu("10de", "06c0", "GF100 [GeForce GTX 480]", slot="01:00.0")], []),
    "hybrid_intel_ampere": (INTEL, "none", "10", [gpu("8086", "9a49", "TigerLake-LP GT2 [Iris Xe Graphics]"), gpu("10de", "2520", "GA106M [GeForce RTX 3060 Mobile]", cls="0302", slot="01:00.0")], []),
    "hybrid_amd_blackwell": (AMD, "none", "10", [gpu("1002", "1900", "Phoenix1", slot="65:00.0"), gpu("10de", "2c58", "GB203M [GeForce RTX 5080 Mobile]", cls="0302", slot="01:00.0")], []),
    "amd_rdna1": (AMD, "none", "3", [gpu("1002", "731f", "Navi 10 [Radeon RX 5700 XT]", slot="03:00.0")], []),
    "amd_rdna4": (AMD, "none", "3", [gpu("1002", "7550", "Navi 48 [Radeon RX 9070 XT]", slot="03:00.0")], []),
    "amd_gcn": (INTEL, "none", "3", [gpu("1002", "67df", "Ellesmere [Radeon RX 480]", slot="03:00.0")], []),
    "intel_arc": (AMD, "none", "3", [gpu("8086", "56a0", "DG2 [Arc A770]", slot="03:00.0")], []),
    "unknown_gpu": (INTEL, "none", "3", [gpu("1234", "1111", "Bochs VGA", slot="00:02.0")], []),
    # real device (ids only): Comet Lake UHD + GTX 1650 Ti Mobile (Max-Q), nvidia-open-dkms on linux-zen
    "laptop_1650ti": (INTEL, "none", "10", [gpu("8086", "9bc4", "CometLake-H GT2 [UHD Graphics]"), gpu("10de", "1f95", "TU117M [GeForce GTX 1650 Ti Mobile]", cls="0302", slot="01:00.0")], []),
    "broadcom_mac": (INTEL, "none", "10", [gpu("8086", "0a2e", "Haswell-ULT"), dev("03:00.0", "0280", "14e4", "43a0")], []),
    "headless_no_gpu": (AMD, "none", "23", [dev("00:00.0", "0600", "1022", "1480")], []),
    "vm_vbox": (INTEL, "oracle", "1", [gpu("80ee", "beef", "VirtualBox Graphics Adapter")], []),
    "vm_qemu": (AMD, "kvm", "1", [gpu("1af4", "1050", "Virtio 1.0 GPU")], []),
    "vm_vmware": (INTEL, "vmware", "1", [gpu("15ad", "0405", "SVGA II Adapter")], []),
    "vm_hyperv": (INTEL, "microsoft", "3", [], []),
    "wsl": (INTEL, "wsl", "", [], []),
}

REPO = """linux linux-lts linux-zen linux-headers linux-lts-headers linux-zen-headers intel-ucode amd-ucode mesa vulkan-intel vulkan-radeon vulkan-nouveau
vulkan-swrast vulkan-virtio vulkan-icd-loader gst-plugin-va linux-firmware-intel linux-firmware-amdgpu linux-firmware-radeon linux-firmware-nvidia
linux-firmware-broadcom linux-firmware-realtek linux-firmware-mediatek linux-firmware-atheros linux-firmware-marvell libva-intel-driver intel-media-driver
intel-media-sdk vpl-gpu-rt nvidia-open nvidia-open-lts nvidia-open-dkms nvidia-utils nvidia-settings egl-wayland libva-nvidia-driver opencl-nvidia
nvidia-580xx-dkms nvidia-580xx-utils nvidia-580xx-settings opencl-nvidia-580xx nvidia-prime switcheroo-control broadcom-wl-dkms virtualbox-guest-utils
open-vm-tools qemu-guest-agent spice-vdagent hyperv bluez bluez-utils sof-firmware alsa-firmware power-profiles-daemon thermald fprintd avahi nss-mdns""".split()
LIB32 = """lib32-mesa lib32-vulkan-intel lib32-vulkan-radeon lib32-vulkan-nouveau lib32-vulkan-swrast lib32-vulkan-icd-loader lib32-nvidia-utils
lib32-opencl-nvidia lib32-nvidia-580xx-utils lib32-opencl-nvidia-580xx""".split()

def write(d, machine, kernels=("linux",), installed=(), repo=None, multilib=True, drop=(), versions=None, secureboot=False, loaded=False, enabled=()):
    """Writes a fixture directory. versions = {pkg: repo_version} to fake a repository newer than the installed system."""
    cpu, virt, chassis, pci, usb = MACHINES[machine]
    os.makedirs(d, exist_ok=True)
    names = list(repo if repo is not None else REPO + (LIB32 if multilib else []))
    names = [n for n in names if n not in drop]
    have = list(kernels) + list(installed)
    files = {"lspci.txt": pci, "lsusb.txt": usb, "lscpu.txt": ["Architecture:  x86_64", f"Vendor ID:   {cpu}", "Model name:  Fake"],
             "virt.txt": [virt], "secureboot.txt": ["1" if secureboot else "0"], "loaded.txt": ["1" if loaded else "0"], "enabled.txt": list(enabled), "chassis.txt": [chassis], "kernels.txt": list(kernels),
             "repo.txt": [f"{n} {(versions or {}).get(n, '1.0-1')}" for n in names], "installed.txt": [f"{n} 1.0-1" for n in have]}
    for f, lines in files.items():
        with open(os.path.join(d, f), "w") as fh:
            fh.write("".join(x + "\n" for x in lines))
    return d
