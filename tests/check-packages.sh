#!/usr/bin/env bash
# Every package named in data/profiles.toml must exist in Arch (core, extra, multilib) or, for the legacy NVIDIA driver, Chaotic-AUR.
# Runs in a container; needs network. SERVICES=1 also installs the packages that provide units and checks every enabled unit exists.
set -euo pipefail
cd "$(dirname "$0")/.."
docker run --rm --name hwdetect-pkgs --memory 2g -e SERVICES="${SERVICES:-}" -v "$PWD:/w:ro" archlinux:latest bash -c '
printf "[multilib]\nInclude = /etc/pacman.d/mirrorlist\n" >> /etc/pacman.conf
pacman -Syu --noconfirm --needed python >/dev/null 2>&1
pacman -Slq | sort -u > /tmp/arch
curl -fsSL https://cdn-mirror.chaotic.cx/chaotic-aur/x86_64/chaotic-aur.db | bsdtar -tf - | sed -nE "s|^(.+)-[^-]+-[^-]+/\$|\1|p" | sort -u > /tmp/chaotic
python3 -I - <<"PY"
import os, subprocess, sys, tomllib
arch = set(open("/tmp/arch").read().split()); chaotic = set(open("/tmp/chaotic").read().split())
profiles = tomllib.load(open("/w/data/profiles.toml", "rb"))["profile"]
names, units = {}, {}
for p in profiles:
    km = p.get("kernel_module", {})
    for n in p.get("packages", []) + p.get("lib32", []) + list(km.get("prebuilt", {}).values()) + ([km["dkms"]] if km else []):
        if n != "{kmod}": names[n] = p["id"]
    for s in p.get("services", []): units[s] = p
bad = [n for n in names if not any(a in arch | chaotic for a in n.split("|"))]
only = sorted(n for n in names if n not in arch and n in chaotic)
print(f"{len(names)} package names, {len(names) - len(bad) - len(only)} in Arch, only in Chaotic-AUR: {only}")
if bad: sys.exit(f"MISSING: {bad}")
if os.environ.get("SERVICES"):
    want = sorted({a for p in units.values() for n in p["packages"] if n != "{kmod}" for a in [n.split("|")[0]] if a in arch} | {"nvidia-utils"})
    subprocess.run(["pacman", "-S", "--noconfirm", "--needed", *want], check=True, capture_output=True)
    missing = [u for u, p in units.items() if "580xx" not in p["id"] and not os.path.exists(f"/usr/lib/systemd/system/{u}")]
    if missing: sys.exit(f"MISSING UNITS: {missing}")
    print(f"{len(units)} enabled units exist")
PY'
