import json, os, shutil, subprocess, sys, tempfile, unittest
sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import machines as M

TOOL = os.path.join(ROOT, "sunshine-hwdetect")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_tool(self, *args, env=None):
        e = dict(os.environ, SUNSHINE_HW_DATA=os.path.join(ROOT, "data"))
        e.update(env or {})
        return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, env=e, stdin=subprocess.DEVNULL, timeout=30)

    def plan(self, machine, free=False, **kw):
        d = M.write(os.path.join(self.tmp, machine), machine, **kw)
        r = self.run_tool("plan", "--json", "--fixture", d, *(["--free"] if free else []))
        self.assertEqual(r.returncode, 0, r.stderr)
        p = json.loads(r.stdout)
        p["pk"] = [i["pkg"] for i in p["install"]]
        return p

    def check(self, p, has=(), hasnt=()):
        for x in has:
            self.assertIn(x, p["pk"], p)
        for x in hasnt:
            self.assertNotIn(x, p["pk"], p)
        self.assertEqual(len(p["pk"]), len(set(p["pk"])), "duplicates")


class Plans(Base):
    def test_system_paths_are_absolute_without_a_test_root(self):
        import importlib.machinery, importlib.util
        loader = importlib.machinery.SourceFileLoader("hw", TOOL)
        hw = importlib.util.module_from_spec(importlib.util.spec_from_loader("hw", loader)); loader.exec_module(hw)
        os.environ.pop("SUNSHINE_HW_ROOT", None)
        self.assertEqual(hw.root_path("/etc/nsswitch.conf"), "/etc/nsswitch.conf")
        if os.path.isdir("/usr/lib/modules"):
            self.assertTrue(all(d.startswith("/usr/lib/modules/") for d in hw.module_dirs()))
            self.assertEqual(bool(hw.live_kernels(os.environ.get("SUNSHINE_HW_ROOT", "") or "/")), bool(hw.module_dirs()))

    def test_every_machine_plans(self):
        for m in M.MACHINES:
            self.plan(m)

    def test_intel_laptop(self):
        p = self.plan("intel_laptop")
        self.check(p, ["intel-ucode", "mesa", "vulkan-intel", "lib32-vulkan-intel", "intel-media-driver", "vpl-gpu-rt", "linux-firmware-intel", "sof-firmware", "bluez", "power-profiles-daemon", "thermald", "fprintd", "avahi"],
                   ["amd-ucode", "libva-intel-driver", "intel-media-sdk", "nvidia-utils", "nvidia-prime", "broadcom-wl-dkms"])
        self.assertTrue(all(i["kind"] == "safe" and i["why"] and i["profile"] for i in p["install"]))

    def test_intel_old(self):
        self.check(self.plan("intel_old"), ["libva-intel-driver"], ["intel-media-driver", "vpl-gpu-rt", "power-profiles-daemon", "bluez"])

    def test_amd(self):
        self.check(self.plan("amd_desktop"), ["amd-ucode", "vulkan-radeon", "lib32-vulkan-radeon", "linux-firmware-amdgpu", "linux-firmware-realtek"], ["thermald", "intel-ucode"])

    def test_nvidia_open_prebuilt(self):
        p = self.plan("nv_turing_desktop")
        self.check(p, ["nvidia-open", "nvidia-utils", "lib32-nvidia-utils"], ["nvidia-open-dkms", "linux-headers", "vulkan-nouveau", "nvidia-prime"])
        self.assertEqual([i["kind"] for i in p["install"] if i["pkg"] == "nvidia-open"], ["driver"])

    def test_nvidia_two_prebuilt(self):
        self.check(self.plan("nv_turing_desktop", kernels=("linux", "linux-lts")), ["nvidia-open", "nvidia-open-lts"], ["nvidia-open-dkms"])

    def test_nvidia_custom_kernel_uses_only_dkms(self):
        self.check(self.plan("nv_turing_desktop", kernels=("linux", "linux-zen")), ["nvidia-open-dkms", "linux-headers", "linux-zen-headers"], ["nvidia-open", "nvidia-open-lts"])

    def test_distro_prebuilt_by_suffix(self):
        p = self.plan("nv_turing_desktop", kernels=("linux-cachyos",), repo=M.REPO + ["linux-cachyos", "linux-cachyos-nvidia-open"])
        self.check(p, ["linux-cachyos-nvidia-open"], ["nvidia-open-dkms"])

    def test_unknown_new_id_is_open(self):
        self.check(self.plan("nv_new_unknown"), ["nvidia-open"], ["vulkan-nouveau"])

    def test_generations(self):
        for m in ("nv_gtx16", "nv_quadro_turing", "nv_rtx30_desktop", "nv_rtx40_desktop", "nv_rtx50_desktop"):
            self.check(self.plan(m), ["nvidia-open", "nvidia-utils", "egl-wayland"], ["nvidia-580xx-dkms", "vulkan-nouveau", "nvidia-prime"])
        self.check(self.plan("nv_fermi"), ["vulkan-nouveau"], ["nvidia-open", "nvidia-580xx-dkms"])

    def test_unlisted_pascal_id_is_580_not_nouveau(self):
        self.check(self.plan("nv_pascal_unlisted"), ["nvidia-580xx-dkms"], ["nvidia-open", "vulkan-nouveau"])

    def test_hybrid_new_generations(self):
        for m, gpu in (("hybrid_intel_ampere", "vulkan-intel"), ("hybrid_amd_blackwell", "vulkan-radeon")):
            p = self.plan(m)
            self.check(p, ["nvidia-open", "nvidia-prime", "switcheroo-control", gpu])
            self.assertNotIn("hybrid-nvidia-turing", p["profiles"])

    def test_amd_and_intel_generations(self):
        for m in ("amd_rdna1", "amd_rdna4", "amd_gcn"):
            self.check(self.plan(m), ["vulkan-radeon", "linux-firmware-amdgpu", "lib32-vulkan-radeon"], ["nvidia-utils", "vulkan-intel"])
        self.check(self.plan("intel_arc"), ["vulkan-intel", "linux-firmware-intel"], ["nvidia-utils", "vulkan-radeon"])

    def test_unknown_gpu_gets_the_safe_default(self):
        self.check(self.plan("unknown_gpu"), ["mesa", "vulkan-swrast"], ["nvidia-utils", "nvidia-open", "vulkan-radeon"])

    def test_secure_boot_warns_for_the_nvidia_module(self):
        self.assertTrue(any("Secure Boot" in n for n in self.plan("nv_turing_desktop", secureboot=True)["notes"]))
        self.assertFalse(any("Secure Boot" in n for n in self.plan("nv_turing_desktop")["notes"]))
        self.assertFalse(any("Secure Boot" in n for n in self.plan("amd_desktop", secureboot=True)["notes"]))

    def test_id_lists_are_clean(self):
        import re
        seen = {}
        for n in ("nvidia-580", "nvidia-470", "nvidia-390", "intel-vaapi", "intel-media-sdk"):
            with open(os.path.join(ROOT, "data/ids", n + ".ids")) as fh:
                text = fh.read()
            toks = [t for l in text.splitlines() for t in l.split("#", 1)[0].split()]
            self.assertTrue(all(re.fullmatch(r"[0-9a-f]{4}", t) for t in toks), n)
            self.assertEqual(len(toks), len(set(toks)), "duplicates in " + n)
            seen[n] = set(toks)
        for a in ("nvidia-580", "nvidia-470", "nvidia-390"):
            for b in ("nvidia-580", "nvidia-470", "nvidia-390"):
                if a < b:
                    self.assertFalse(seen[a] & seen[b], f"{a} and {b} overlap")

    INSTALLED_LAPTOP = ("linux-firmware-nvidia", "nvidia-open-dkms", "nvidia-utils", "nvidia-settings", "libva-nvidia-driver", "opencl-nvidia",
                        "lib32-nvidia-utils", "lib32-opencl-nvidia", "nvidia-prime", "switcheroo-control", "egl-wayland", "linux-zen-headers",
                        "garuda-hardware-profile-nvidia")

    def laptop(self, **kw):
        return self.plan("laptop_1650ti", kernels=("linux-zen",), installed=self.INSTALLED_LAPTOP, **kw)

    def test_firmware_package_is_not_another_driver(self):
        p = self.laptop(loaded=True)
        self.assertEqual(p["blocked"], [])
        self.assertIn("gpu-nvidia-open", p["profiles"])
        self.assertTrue(any("nvidia-open-dkms is installed and loaded" in n for n in p["notes"]), p["notes"])
        self.check(p, [], ["nvidia-open", "vulkan-nouveau"])

    def test_installed_not_loaded_says_so(self):
        self.assertTrue(any("not loaded" in n for n in self.laptop()["notes"]))

    def test_real_laptop_offers_the_disabled_services(self):
        p = self.laptop(loaded=True)
        for u in ("nvidia-suspend.service", "nvidia-resume.service", "nvidia-hibernate.service", "switcheroo-control.service"):
            self.assertIn(u, p["enable"])
        on = self.laptop(loaded=True, enabled=p["enable"])
        self.assertEqual(on["enable"], [])

    def test_missing_hybrid_pieces_are_listed(self):
        inst = tuple(x for x in self.INSTALLED_LAPTOP if x not in ("nvidia-settings", "libva-nvidia-driver", "nvidia-prime"))
        p = self.plan("laptop_1650ti", kernels=("linux-zen",), installed=inst)
        self.check(p, ["nvidia-settings", "libva-nvidia-driver", "nvidia-prime"], ["nvidia-open"])

    def test_blocked_never_says_up_to_date(self):
        d = M.write(os.path.join(self.tmp, "b"), "nv_turing_desktop", installed=("nvidia-580xx-dkms",))
        out = self.run_tool("plan", "--fixture", d).stdout
        self.assertIn("blocked", out)
        self.assertNotIn("up to date", out)

    def test_pascal_580(self):
        self.check(self.plan("nv_pascal"), ["nvidia-580xx-dkms", "linux-headers", "nvidia-580xx-utils"], ["nvidia-open", "nvidia-utils", "vulkan-nouveau"])

    def test_pascal_without_chaotic_falls_back(self):
        p = self.plan("nv_pascal", drop=("nvidia-580xx-dkms", "nvidia-580xx-utils", "nvidia-580xx-settings", "opencl-nvidia-580xx"))
        self.check(p, ["vulkan-nouveau", "mesa"], ["nvidia-580xx-dkms", "linux-headers"])
        self.assertIn("gpu-nvidia-580xx", [b["profile"] for b in p["blocked"]])

    def test_kepler_and_free(self):
        self.check(self.plan("nv_kepler"), ["vulkan-nouveau"], ["nvidia-open", "nvidia-580xx-dkms"])
        self.check(self.plan("nv_turing_desktop", free=True), ["vulkan-nouveau"], ["nvidia-open", "nvidia-utils"])

    def test_hybrid(self):
        p = self.plan("hybrid_turing")
        self.check(p, ["nvidia-open", "nvidia-prime", "switcheroo-control", "vulkan-intel"])
        self.assertIn("hybrid-nvidia-turing", p["profiles"])
        p = self.plan("hybrid_amd_ada")
        self.check(p, ["nvidia-open", "nvidia-prime", "vulkan-radeon", "linux-firmware-mediatek"])
        self.assertNotIn("hybrid-nvidia-turing", p["profiles"])

    def test_hybrid_free_has_no_prime(self):
        self.check(self.plan("hybrid_turing", free=True), ["vulkan-nouveau"], ["nvidia-prime"])

    def test_broadcom(self):
        self.check(self.plan("broadcom_mac"), ["broadcom-wl-dkms", "linux-headers", "linux-firmware-broadcom"])

    def test_no_gpu_and_vms(self):
        self.check(self.plan("headless_no_gpu"), ["amd-ucode"], ["mesa", "vulkan-swrast"])
        self.check(self.plan("vm_vbox"), ["virtualbox-guest-utils", "vulkan-swrast"], ["intel-ucode", "avahi"])
        self.check(self.plan("vm_qemu"), ["qemu-guest-agent", "spice-vdagent", "vulkan-virtio"], ["amd-ucode"])
        self.check(self.plan("vm_vmware"), ["open-vm-tools"])
        self.check(self.plan("vm_hyperv"), ["hyperv"])
        self.assertEqual(self.plan("wsl")["pk"], [])

    def test_multilib_off(self):
        p = self.plan("amd_desktop", multilib=False)
        self.assertFalse([x for x in p["pk"] if x.startswith("lib32-")])
        self.assertTrue(any("multilib" in n for n in p["notes"]))

    def test_missing_packages_are_reported(self):
        p = self.plan("amd_desktop", drop=("linux-firmware-radeon",))
        self.assertIn("linux-firmware-radeon", p["missing"])
        self.check(p, ["vulkan-radeon"], ["linux-firmware-radeon"])

    def test_installed_is_not_reinstalled(self):
        p = self.plan("amd_desktop", installed=("mesa", "amd-ucode"))
        self.check(p, [], ["mesa", "amd-ucode"])
        self.assertIn("mesa", p["present"])

    def test_other_nvidia_driver_is_never_replaced(self):
        p = self.plan("nv_turing_desktop", installed=("nvidia-580xx-dkms", "nvidia-580xx-utils"))
        self.check(p, [], ["nvidia-open", "nvidia-utils", "vulkan-nouveau"])
        self.assertIn("gpu-nvidia-open", [b["profile"] for b in p["blocked"]])

    def test_existing_dkms_is_kept(self):
        self.check(self.plan("nv_turing_desktop", installed=("nvidia-open-dkms",)), ["linux-headers", "nvidia-utils"], ["nvidia-open", "nvidia-open-dkms"])

    def test_prebuilt_that_cannot_cover_new_kernel_blocks(self):
        p = self.plan("nv_turing_desktop", kernels=("linux", "linux-zen"), installed=("nvidia-open",))
        self.check(p, [], ["nvidia-open-dkms"])
        self.assertTrue(p["blocked"])

    def test_stale_kernel_blocks_modules(self):
        p = self.plan("nv_turing_desktop", versions={"linux": "2.0-1"})
        self.check(p, ["amd-ucode", "vulkan-nouveau"], ["nvidia-open", "nvidia-utils"])
        self.assertTrue(any("update" in b["reason"].lower() for b in p["blocked"]))

    def test_no_headers_blocks(self):
        self.check(self.plan("nv_pascal", drop=("linux-headers",)), ["vulkan-nouveau"], ["nvidia-580xx-dkms"])

    def test_tlp_user_keeps_tlp(self):
        self.check(self.plan("intel_laptop", installed=("tlp",)), ["thermald"], ["power-profiles-daemon"])


FAKE = r'''#!/usr/bin/env python3
import os, sys
log = os.environ["FAKE_LOG"]; name = os.path.basename(sys.argv[0]); a = sys.argv[1:]
open(log, "a").write(name + " " + " ".join(a) + "\n")
db = os.path.join(os.environ["SUNSHINE_HW_FACTS"], "installed.txt")
if name == "pacman" and a and a[0] == "-S":
    if os.environ.get("FAKE_OFFLINE"): sys.exit(1)
    with open(db, "a") as f: f.writelines(p + " 1.0-1\n" for p in a[1:] if not p.startswith("-"))
if name == "pacman" and a and a[0] == "-R":
    gone = [p for p in a[1:] if not p.startswith("-")]
    keep = [l for l in open(db) if l.split()[0] not in gone]
    open(db, "w").writelines(keep)
if name == "modinfo" and os.environ.get("FAKE_NO_MODULE"): sys.exit(1)
if name == "mkinitcpio" and os.environ.get("FAKE_BAD_INITRAMFS") and os.path.exists(os.path.join(os.environ["SUNSHINE_HW_ROOT"], "etc/mkinitcpio.conf.d/sunshine-nvidia.conf")): sys.exit(1)
'''


class Apply(Base):
    def setup_machine(self, machine, **kw):
        self.facts = M.write(os.path.join(self.tmp, "facts"), machine, **kw)
        self.root = os.path.join(self.tmp, "root")
        bindir = os.path.join(self.tmp, "bin")
        for d in (bindir, os.path.join(self.root, "usr/lib/modules/1.0-arch1"), os.path.join(self.root, "boot"), os.path.join(self.root, "etc"), os.path.join(self.root, "var/lib/sunshine")):
            os.makedirs(d, exist_ok=True)
        open(os.path.join(self.root, "usr/lib/modules/1.0-arch1/pkgbase"), "w").write("linux\n")
        open(os.path.join(self.root, "boot/initramfs-linux.img"), "w").write("x")
        open(os.path.join(self.root, "etc/nsswitch.conf"), "w").write("hosts: mymachines resolve [!UNAVAIL=return] files dns\n")
        for n in ("pacman", "modinfo", "mkinitcpio", "systemctl", "snapper"):
            p = os.path.join(bindir, n); open(p, "w").write(FAKE); os.chmod(p, 0o755)
        self.log = os.path.join(self.tmp, "log"); open(self.log, "w").close()
        self.env = {"SUNSHINE_HW_ROOT": self.root, "SUNSHINE_HW_FACTS": self.facts, "FAKE_LOG": self.log, "PATH": bindir + ":" + os.environ["PATH"]}

    def apply(self, *args, **env):
        return self.run_tool("apply", *args, env=dict(self.env, **env))

    def calls(self):
        return open(self.log).read()

    def exists(self, rel):
        return os.path.exists(os.path.join(self.root, rel))

    def test_without_consent_nothing_happens(self):
        self.setup_machine("nv_turing_desktop")
        for a in ((), ("--hook",)):
            r = self.apply(*a)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("pacman -S", self.calls())
            self.assertIn("nvidia-open", r.stdout)

    def test_dry_run(self):
        self.setup_machine("nv_turing_desktop")
        r = self.apply("--yes", "--gpu", "--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("pacman -S", self.calls())
        self.assertFalse(self.exists("etc/modprobe.d/sunshine-nvidia.conf"))

    def test_yes_without_gpu_leaves_the_driver(self):
        self.setup_machine("nv_turing_desktop")
        self.assertEqual(self.apply("--yes").returncode, 0)
        self.assertIn("amd-ucode", self.calls())
        self.assertNotIn("nvidia-open", self.calls())
        self.assertFalse(self.exists("etc/mkinitcpio.conf.d/sunshine-nvidia.conf"))

    def test_full_and_idempotent(self):
        self.setup_machine("nv_turing_desktop")
        r = self.apply("--yes", "--gpu")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(self.exists("etc/mkinitcpio.conf.d/sunshine-nvidia.conf"))
        self.assertIn("modinfo -k 1.0-arch1 nvidia", self.calls())
        self.assertIn("mkinitcpio -P", self.calls())
        self.assertIn("systemctl enable nvidia-suspend.service", self.calls())
        self.assertIn("mdns_minimal [NOTFOUND=return] resolve", open(os.path.join(self.root, "etc/nsswitch.conf")).read())
        open(self.log, "w").close()
        r = self.apply("--yes", "--gpu")
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("pacman -S", self.calls())
        self.assertNotIn("mkinitcpio", self.calls())

    def test_offline(self):
        self.setup_machine("nv_turing_desktop")
        r = self.apply("--yes", "--gpu", FAKE_OFFLINE="1")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(self.exists("etc/mkinitcpio.conf.d/sunshine-nvidia.conf"))
        self.assertNotIn("pacman -R", self.calls())

    def test_module_missing_is_rolled_back(self):
        self.setup_machine("nv_turing_desktop", installed=("amd-ucode",))
        r = self.apply("--yes", "--gpu", FAKE_NO_MODULE="1")
        self.assertEqual(r.returncode, 1)
        removed = [l for l in self.calls().splitlines() if l.startswith("pacman -R")]
        self.assertTrue(removed and "nvidia-open" in removed[0])
        self.assertNotIn("amd-ucode", removed[0])
        self.assertNotIn("mesa", removed[0])
        self.assertFalse(self.exists("etc/mkinitcpio.conf.d/sunshine-nvidia.conf"))

    def test_broken_initramfs_removes_our_config(self):
        self.setup_machine("nv_turing_desktop")
        r = self.apply("--yes", "--gpu", FAKE_BAD_INITRAMFS="1")
        self.assertEqual(r.returncode, 1)
        self.assertFalse(self.exists("etc/mkinitcpio.conf.d/sunshine-nvidia.conf"))
        self.assertEqual(self.calls().count("mkinitcpio -P"), 2)
        self.assertIn("rollback", (r.stdout + r.stderr).lower())

    def test_leftover_module_directory_is_ignored(self):
        self.setup_machine("nv_turing_desktop")
        os.makedirs(os.path.join(self.root, "usr/lib/modules/0.9-old"))
        self.assertEqual(self.apply("--yes", "--gpu").returncode, 0)
        self.assertNotIn("modinfo -k 0.9-old", self.calls())

    def test_prompts_on_a_terminal_remember_an_explicit_no(self):
        import pty
        self.setup_machine("nv_turing_desktop")
        pid, fd = pty.fork()
        if pid == 0:
            os.execve(sys.executable, [sys.executable, TOOL, "apply", "--hook"], dict(os.environ, SUNSHINE_HW_DATA=os.path.join(ROOT, "data"), **self.env))
        out = b""
        for question in (b"[Y/n]", b"[y/N]"):
            while question not in out:
                out += os.read(fd, 1024)
            os.write(fd, b"n\n")
        try:
            while os.read(fd, 1024):
                pass
        except OSError:
            pass
        self.assertEqual(os.waitpid(pid, 0)[1], 0)
        declined = open(os.path.join(self.root, "var/lib/sunshine/hwdetect-declined")).read().split()
        self.assertTrue({"nvidia-open", "amd-ucode"} <= set(declined))
        self.assertNotIn("pacman -S", self.calls())

    def test_hook_respects_declined(self):
        self.setup_machine("amd_desktop")
        d = self.run_tool("plan", "--json", "--fixture", self.facts)
        names = [i["pkg"] for i in json.loads(d.stdout)["install"]]
        open(os.path.join(self.root, "var/lib/sunshine/hwdetect-declined"), "w").write("\n".join(names) + "\n")
        self.assertEqual(self.apply("--hook", "--yes").returncode, 0)
        self.assertNotIn("pacman -S", self.calls())


if __name__ == "__main__":
    unittest.main()
