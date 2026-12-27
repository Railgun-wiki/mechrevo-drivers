# Mechrevo Linux Kernel Drivers (`mechrevo-drivers`)

Standalone Mechrevo / Uniwill Linux kernel driver repository based on upstream [`tuxedo-drivers`](https://gitlab.com/tuxedocomputers/development/packages/tuxedo-drivers) tag **`v4.26.1`**.

- **Active branch:** `mechrevo-v4.26.1` (branched cleanly from upstream `v4.26.1`, excluding unrelated third-party packaging/project files)
- **Upstream tracking:** `main` tracks `tuxedocomputers/tuxedo-drivers`
- **Repository:** `https://github.com/Railgun-wiki/mechrevo-drivers`

---

## What Changed Over Upstream `v4.26.1`

1. **Mechrevo DMI & Model-Scoped EC Regmaps (`src/uniwill_mechrevo_quirks.h`)**
   - Supports Mechrevo AMD & Intel Uniwill ODM laptops (`GM5HG0A` 翼龙15 Pro, `GM5IXxA` 翼龙15 Intel, `GM6IXxB` 旷世16 Super, `GMxRGxx` 蛟龙16, `WUJIE14P` 无界14 Pro, plus generic fallback) with zero regression on TUXEDO hardware.
   - Guards legacy `0x0741` manual-mode EC writes in probe, remove, and resume (`v4.26.1`) behind `(!regmap || !regmap->has_fan_table)` so modern hardware fan tables are never disrupted.
2. **Performance Mode, Mode Button & Platform Profile (`perf_mode`, `power_led_mode`, `platform_profile`)**
   - Atomic EC transactions across `0x0751`, `0x0726`, `0x0727`, and `0x07A5` with readback verification and rollback on failure.
   - On `GM5HG0A`, probe observes and preserves the EC startup mode, WMI mode-button events cycle `office -> gaming -> turbo -> office` (`custom -> office`), suspend/resume preserves only the prior custom light bit, and `s2idle` suspend/`resume_early` saves and restores the i8042 controller command byte (`WCTR` + `KBD_ENABLE`) before `atkbd` resumes so the built-in keyboard recovers cleanly from AMD S0i3.
3. **CPU Power & Thermal Limits (`tdp_spl`, `tdp_sppt`, `tdp_fppt`, `tcc_offset`)**
   - Exposes custom SPL/sPPT/fPPT (`0x0783`–`0x0785`, with `0x0727 bit 7` PL4×2 scaling) and TCC (`0x0786`) with model bounds and post-write readback verification.
4. **Read-Only EC Factory Defaults & Adapter Diagnostics (`ec_defaults/*`)**
   - Uses model-scoped register fields in `struct uniwill_ec_regmap` (gated on `has_ec_defaults`) to expose per-mode EC factory defaults (`0x0730`–`0x0737` Gaming/Office, `0x07A7`–`0x07AA` Turbo, `0x07D8`–`0x07DA` TCC, `tcc_mode` indicating `absolute_c` vs `offset_below_tjmax`, `0x0727 bit 7` `pl4_double_flag`, and `0x049F bits[6:3]` `adapter_type`).
5. **Fan Controls & Read-Only `hwmon` Telemetry (`fan_boost`, `over_boost`, `fan_quiet`, `fan_curve1..3`, `uniwill_ec`)**
   - Gates `fan_boost` (using `regmap->fan_boost_bit`), `over_boost`, and `fan_quiet` (`0x07A5 bit 2`) per-model via `has_fan_boost` / `has_over_boost` / `has_fan_quiet` so generic/unmatched Uniwill systems never receive unverified writable nodes.
   - Validates 16-point / 48-byte hardware fan curves (`FanTable1p5` and 3-fan `FanTable2p0`) with table disable/readback/rollback protection.
   - Registers a read-only Linux `hwmon` device (`uniwill_ec`) backed by model-scoped regmap addresses for CPU/GPU/Mid fan RPM, PWM duty, and EC temperatures (3rd-fan channels automatically appear once populated in a model's regmap).
6. **NVIDIA cTGP & Dynamic Boost Controls (`tuxedo_nvidia_power_ctrl`)**
   - Exposes `ctgp_offset` (`0x0744`), `ctgp_offset_max`, `db_offset` (`0x0746`), `db_offset_max`, `ctgp_enable` (`0x0743 bit 2`), `db_enable` (`0x0743 bit 1`), and `tpp_offset` (`0x0745`) via a clean `attribute_group` (with IBP blacklist visibility and exit cleanup), mutex locking, `0..25 W` default bounds (configurable up to `50 W` via module parameters `ctgp_offset_max` / `db_offset_max`), and readback/rollback protection.
7. **Driver Cleanups & Module Dependency Fix**
   - Routes ACPI `AMW0.OEMG` through the registered WMI interface (breaking the `tuxedo_keyboard` ↔ `uniwill_wmi` module cycle).
   - Cleans up `ac_auto_boot`, `usb_powershare`, and `mini_led_local_dimming` sysfs groups on module removal and skips the `LOCAL_DIMMING_OFF` WMI call on non-Mini-LED machines.

---

## Sysfs & `hwmon` Interface Overview

Full kernel ABI specification: [Documentation/ABI/testing/sysfs-platform-mechrevo](Documentation/ABI/testing/sysfs-platform-mechrevo).

| Path | Mode | EC Register / Source | Description |
| :--- | :---: | :--- | :--- |
| `/sys/devices/platform/tuxedo_keyboard/perf_mode` | `rw` | `0x0751`, `0x0726`, `0x0727`, `0x07A5` | `office`, `gaming`, `turbo`, `custom` |
| `/sys/devices/platform/tuxedo_keyboard/power_led_mode` | `rw` | `0x07A5 bits[1:0]` | Power button LED index (`0..3`) |
| `/sys/devices/platform/tuxedo_keyboard/tdp_{spl,sppt,fppt}` | `rw` | `0x0783`–`0x0785` | Custom CPU SPL/sPPT/fPPT in Watts (+ `*_min`/`*_max`) |
| `/sys/devices/platform/tuxedo_keyboard/tcc_offset` | `rw` | `0x0786` | AMD target °C / Intel TjMax offset (+ `*_min`/`*_max`) |
| `/sys/devices/platform/tuxedo_keyboard/ec_defaults/*` | `ro` | Regmap (`0x0730`–`0x0737`, `0x07A7`–`0x07AA`, `0x07D8`–`0x07DA`, `0x0727`, `0x049F`) | Factory Gaming/Office/Turbo TDP, D-State, TCC, `tcc_mode`, `pl4_double_flag`, `adapter_type` (gated by `has_ec_defaults`) |
| `/sys/devices/platform/tuxedo_keyboard/fan_boost` | `rw` | `reg_perf_mode` / `fan_boost_bit` | Full-speed fan override (`0`/`1`, gated by `has_fan_boost`) |
| `/sys/devices/platform/tuxedo_keyboard/over_boost` | `rw` | `0x07A5 bit 4` | OverBoost status bit (`0`/`1`, gated by `has_over_boost`) |
| `/sys/devices/platform/tuxedo_keyboard/fan_quiet` | `rw` | `0x07A5 bit 2` | Quiet fan mode bit (`0`/`1`, gated by `has_fan_quiet`) |
| `/sys/devices/platform/tuxedo_keyboard/fan_curve{1,2,3}` | `rw` (bin) | `0x0F00`..`0x0FEF` | Validated 48-byte / 16-point hardware fan tables |
| `/sys/devices/platform/tuxedo_keyboard/dgpu_power` | `rw` (restricted) | ACPI `AMW0.OEMG(0x0300)` | Status (`0`/`1`) & restore only; live power-off returns `-EOPNOTSUPP` |
| `/sys/devices/platform/tuxedo_keyboard/mux_scheme` | `ro` | Quirk table | Reboot-time display MUX scheme (`amd`/`intel`/`none`) |
| `/sys/class/hwmon/hwmon*/` (`name = uniwill_ec`) | `ro` | Regmap (`0x043E`, `0x044F`, `0x0464:0x0465`, `0x046C:0x046D`, `0x1804`, `0x1809`) | `temp1/2_input`, `fan1/2/3_input`, `pwm1/2/3` (channel-gated) |
| `/sys/devices/platform/tuxedo_nvidia_power_ctrl/{ctgp_offset,ctgp_offset_max,db_offset,db_offset_max,ctgp_enable,db_enable,tpp_offset}` | `rw` / `ro` | `0x0743`–`0x0746` | NVIDIA cTGP & Dynamic Boost controls (`0..25 W` default, up to `50 W` via module params) |

---

## Building, Testing, and Exporting Patches

### Run Standalone Unit Tests (No EC Hardware Access)

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

### Build External Kernel Modules

```bash
# GCC-built kernel (e.g., LTS / Ubuntu)
make -C "/usr/lib/modules/$(uname -r)/build" M="$PWD" -j"$(nproc)" modules

# Clang/LLVM-built kernel (e.g., CachyOS)
make -C "/usr/lib/modules/$(uname -r)/build" M="$PWD" LLVM=1 -j"$(nproc)" modules
```

### Export Patch Series From Git

Patches are generated directly from the commit history on `mechrevo-v4.26.1` relative to upstream tag `v4.26.1`:

```bash
git format-patch -N --no-signature v4.26.1..HEAD -o exported-patches/
```

---

## Safety Notes

- **dGPU runtime power-off remains disabled (`-EOPNOTSUPP`).** Restoring an already-off rail is a distinct operation. Neither a successful build nor this repository establishes that Linux ACPI eject, DRM, PCI multifunction removal, and firmware `_PSC` state transitions are safe on live hardware.
- **No automatic module loading or EC writes** are performed by CI workflows or unit tests.
- **NVIDIA Dynamic Boost on Linux** additionally requires userspace `nvidia-powerd` to handle ACPI `\_SB.NPCF` notifications.
