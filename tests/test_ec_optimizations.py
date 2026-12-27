"""Exercise EC factory defaults, adapter_type, fan_quiet, hwmon helpers, multi-model gating, and NVIDIA cTGP/DB bounds."""

import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
KEYBOARD = (ROOT / "src/uniwill_keyboard.h").read_text()
QUIRKS = (ROOT / "src/uniwill_mechrevo_quirks.h").read_text()
NVIDIA = (ROOT / "src/tuxedo_nb02_nvidia_power_ctrl/tuxedo_nb02_nvidia_power_ctrl.c").read_text()


def function(source, name):
    match = re.search(
        r"^(?:static )?(?:unsigned )?(?:int|bool|void|u8|u16) " + name + r"\([^;]*?\)\n\{",
        source,
        re.M,
    )
    if not match:
        raise AssertionError(f"Function {name} missing")
    start = match.start()
    pos = match.end()
    depth = 1
    while depth:
        depth += (source[pos] == "{") - (source[pos] == "}")
        pos += 1
    return source[start:pos]


class EcOptimizationTests(unittest.TestCase):
    def test_defaults_quiet_hwmon_and_nvidia_bounds(self):
        preamble = r"""
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define BIT(n) (1U << (n))
#define DEFINE_MUTEX(n) int n
#define min_t(type, x, y) ((type)(x) < (type)(y) ? (type)(x) : (type)(y))
#define pr_err(...) ((void)0)
#define NB02_FAN_SPEED_MAX 0xc8
#define NVIDIA_POWER_CTRL_OFFSET_HARD_MAX 50
#define UW_EC_REG_CTGP_DB_ENABLE 0x0743
#define UW_EC_REG_CTGP_DB_ENABLE_BIT_GENERAL_ENABLE 0x01
#define UW_EC_REG_CTGP_DB_ENABLE_BIT_DB_ENABLE 0x02
#define UW_EC_REG_CTGP_DB_ENABLE_BIT_CTGP_ENABLE 0x04
#define UW_EC_REG_CTGP_DB_CTGP_OFFSET 0x0744
#define UW_EC_REG_CTGP_DB_TPP_OFFSET 0x0745
#define UW_EC_REG_CTGP_DB_DB_OFFSET 0x0746

static DEFINE_MUTEX(uniwill_mechrevo_ec_lock);
static DEFINE_MUTEX(nvidia_power_ctrl_lock);
struct uniwill_ec_regmap {
    u8 fan_channels;
    u8 has_fan_quiet;
    u8 has_ec_defaults;
    u16 reg_power_led;
    u16 reg_adapter_type;
    u16 reg_fan1_rpm_hi;
    u16 reg_fan1_rpm_lo;
    u16 reg_fan2_rpm_hi;
    u16 reg_fan2_rpm_lo;
    u16 reg_fan3_rpm_hi;
    u16 reg_fan3_rpm_lo;
    u16 reg_fan1_pwm;
    u16 reg_fan2_pwm;
    u16 reg_fan3_pwm;
};
static struct uniwill_ec_regmap regmap = {
    .fan_channels = 2,
    .has_fan_quiet = 1,
    .has_ec_defaults = 1,
    .reg_power_led = 0x07A5,
    .reg_adapter_type = 0x049F,
    .reg_fan1_rpm_hi = 0x0464,
    .reg_fan1_rpm_lo = 0x0465,
    .reg_fan2_rpm_hi = 0x046C,
    .reg_fan2_rpm_lo = 0x046D,
    .reg_fan3_rpm_hi = 0x0000,
    .reg_fan3_rpm_lo = 0x0000,
    .reg_fan1_pwm = 0x1804,
    .reg_fan2_pwm = 0x1809,
    .reg_fan3_pwm = 0x0000,
};
static const struct uniwill_ec_regmap *uniwill_get_active_regmap(void) { return &regmap; }

static u8 ec[65536];
static unsigned reads, writes, fail_read, fail_write, corrupt_read;
static bool locked;
static void mutex_lock(int *lock) { (void)lock; assert(!locked); locked = true; }
static void mutex_unlock(int *lock) { (void)lock; assert(locked); locked = false; }
static int uniwill_read_ec_ram(u16 addr, u8 *val) {
    ++reads;
    if (reads == fail_read) return -EIO;
    *val = (reads == corrupt_read) ? (u8)(ec[addr] ^ 0xFF) : ec[addr];
    return 0;
}
static int uniwill_write_ec_ram(u16 addr, u8 val) {
    ec[addr] = val;
    return ++writes == fail_write ? -EIO : 0;
}
static int uniwill_read_ec_ram_u16(u16 hi_addr, u16 lo_addr, u16 *data) {
    u8 hi = 0, lo = 0;
    int ret = uniwill_read_ec_ram(hi_addr, &hi);
    if (ret) return ret;
    ret = uniwill_read_ec_ram(lo_addr, &lo);
    if (ret) return ret;
    *data = (u16)((hi << 8) | lo);
    return 0;
}
static int has_double_pl4(bool *status) {
    u8 data = 0;
    int ret = uniwill_read_ec_ram(0x0727, &data);
    if (ret) return ret;
    *status = !!(data & BIT(7));
    return 0;
}
"""
        main = r"""
static void reset_ec(void) {
    memset(ec, 0, sizeof(ec));
    reads = writes = fail_read = fail_write = corrupt_read = 0;
    locked = false;
    regmap.fan_channels = 2;
    regmap.has_fan_quiet = 1;
    regmap.has_ec_defaults = 1;
    regmap.reg_adapter_type = 0x049F;
    regmap.reg_fan3_rpm_hi = 0;
    regmap.reg_fan3_rpm_lo = 0;
    regmap.reg_fan3_pwm = 0;
}
int main(void) {
    unsigned int val = 0;
    bool quiet = false;

    /* 1. EC factory defaults: raw, double_pl4 scaling, TCC mask, zero-addr guard, error paths */
    reset_ec();
    assert(uniwill_ec_default_read_value(0, false, false, &val) == -EOPNOTSUPP && reads == 0);
    ec[0x0730] = 55;
    ec[0x0732] = 60;
    ec[0x07D8] = 0x80 | 95;
    ec[0x07D9] = 85;
    ec[0x0727] = 0x00;
    assert(uniwill_ec_default_read_value(0x0730, false, false, &val) == 0 && val == 55);
    assert(uniwill_ec_default_read_value(0x0732, true, false, &val) == 0 && val == 60);
    ec[0x0727] = 0x80; /* double_pl4 enabled */
    assert(uniwill_ec_default_read_value(0x0732, true, false, &val) == 0 && val == 120);
    assert(uniwill_ec_default_read_value(0x07D8, false, true, &val) == 0 && val == 95);
    assert(uniwill_ec_default_read_value(0x07D9, false, true, &val) == 0 && val == 85);
    reads = 0; fail_read = 2; /* fail on 0x0727 double_pl4 read */
    assert(uniwill_ec_default_read_value(0x0732, true, false, &val) == -EIO);

    /* 2. Adapter type extraction: 0x049F bits[6:3] + model capability guard */
    reset_ec();
    ec[0x049F] = (0x09 << 3) | 0x87;
    assert(uniwill_ec_read_adapter_type(&regmap, &val) == 0 && val == 9);
    ec[0x049F] = (0x02 << 3);
    assert(uniwill_ec_read_adapter_type(&regmap, &val) == 0 && val == 2);
    regmap.has_ec_defaults = 0;
    assert(uniwill_ec_read_adapter_type(&regmap, &val) == -EOPNOTSUPP);
    regmap.has_ec_defaults = 1;
    regmap.reg_adapter_type = 0;
    assert(uniwill_ec_read_adapter_type(&regmap, &val) == -EOPNOTSUPP);

    /* 3. fan_quiet (0x07A5 bit 2): model guard + atomic RMW preserving LED[1:0] and OverBoost[4] */
    reset_ec();
    ec[0x07A5] = 0x92; /* bit7=1, bit4=1 (over_boost), bits[1:0]=2 (turbo LED) */
    regmap.has_fan_quiet = 0;
    assert(uniwill_get_fan_quiet(&quiet) == -EOPNOTSUPP);
    assert(uniwill_set_fan_quiet(true) == -EOPNOTSUPP && writes == 0);
    regmap.has_fan_quiet = 1;
    assert(uniwill_get_fan_quiet(&quiet) == 0 && !quiet);
    assert(uniwill_set_fan_quiet(true) == 0);
    assert(ec[0x07A5] == 0x96);
    assert(uniwill_get_fan_quiet(&quiet) == 0 && quiet);
    writes = 0;
    assert(uniwill_set_fan_quiet(true) == 0 && writes == 0); /* no-op */
    assert(uniwill_set_fan_quiet(false) == 0 && ec[0x07A5] == 0x92);
    /* Readback corruption on post-write readback (2nd read) returns -EIO and rolls back */
    reads = 0; corrupt_read = 2;
    assert(uniwill_set_fan_quiet(true) == -EIO && ec[0x07A5] == 0x92);
    corrupt_read = 0;

    /* 4. hwmon PWM scaling and multi-channel RPM/PWM lookup (2-fan & 3-fan models) */
    reset_ec();
    assert(uniwill_ec_pwm_to_hwmon(0, true) == 0);
    assert(uniwill_ec_pwm_to_hwmon(1, true) == 0);
    assert(uniwill_ec_pwm_to_hwmon(1, false) == 1);
    assert(uniwill_ec_pwm_to_hwmon(100, true) == 128);
    assert(uniwill_ec_pwm_to_hwmon(200, true) == 255);
    assert(uniwill_ec_pwm_to_hwmon(250, true) == 255);
    ec[0x0464] = 0x0B; ec[0x0465] = 0xB8; /* 3000 RPM */
    ec[0x046B] = 90; /* unrelated EC byte must not affect fan2 RPM */
    ec[0x046C] = 0x11; ec[0x046D] = 0x94; /* 4500 RPM (0x046C hi, 0x046D lo) */
    assert(uniwill_ec_read_fan_rpm(&regmap, 0, &val) == 0 && val == 3000);
    assert(uniwill_ec_read_fan_rpm(&regmap, 1, &val) == 0 && val == 4500);
    assert(uniwill_ec_read_fan_rpm(&regmap, 2, &val) == -EOPNOTSUPP);
    assert(uniwill_ec_fan_pwm_reg(&regmap, 0) == 0x1804);
    assert(uniwill_ec_fan_pwm_reg(&regmap, 1) == 0x1809);
    assert(uniwill_ec_fan_pwm_reg(&regmap, 2) == 0);
    /* 3-fan model with unverified 3rd fan addresses remains hidden/unsupported */
    regmap.fan_channels = 3;
    assert(uniwill_ec_read_fan_rpm(&regmap, 2, &val) == -EOPNOTSUPP);
    assert(uniwill_ec_fan_pwm_reg(&regmap, 2) == 0);
    /* 3-fan model once addresses are populated exposes channel 2 cleanly */
    regmap.reg_fan3_rpm_hi = 0x0470;
    regmap.reg_fan3_rpm_lo = 0x0471;
    regmap.reg_fan3_pwm = 0x180E;
    ec[0x0470] = 0x07; ec[0x0471] = 0xD0; /* 2000 RPM */
    assert(uniwill_ec_read_fan_rpm(&regmap, 2, &val) == 0 && val == 2000);
    assert(uniwill_ec_fan_pwm_reg(&regmap, 2) == 0x180E);

    /* 5. NVIDIA cTGP / DB bounded writes, effective max hard cap, and enable-bit RMW */
    reset_ec();
    assert(nvidia_power_ctrl_effective_max(25) == 25);
    assert(nvidia_power_ctrl_effective_max(35) == 35);
    assert(nvidia_power_ctrl_effective_max(100) == 50);
    assert(nvidia_power_ctrl_write_bounded(0x0744, 25, 25) == 0 && ec[0x0744] == 25);
    assert(nvidia_power_ctrl_write_bounded(0x0744, 26, 25) == -ERANGE && ec[0x0744] == 25);
    assert(nvidia_power_ctrl_write_bounded(0x0746, 15, 25) == 0 && ec[0x0746] == 15);
    reads = 0; corrupt_read = 2;
    assert(nvidia_power_ctrl_write_bounded(0x0746, 20, 25) == -EIO && ec[0x0746] == 15);
    corrupt_read = 0;

    assert(nvidia_power_ctrl_set_enable_bit(UW_EC_REG_CTGP_DB_ENABLE_BIT_CTGP_ENABLE, true) == 0);
    assert(ec[0x0743] == (0x01 | 0x04));
    assert(nvidia_power_ctrl_set_enable_bit(UW_EC_REG_CTGP_DB_ENABLE_BIT_DB_ENABLE, true) == 0);
    assert(ec[0x0743] == (0x01 | 0x02 | 0x04));
    assert(nvidia_power_ctrl_set_enable_bit(UW_EC_REG_CTGP_DB_ENABLE_BIT_CTGP_ENABLE, false) == 0);
    assert(ec[0x0743] == (0x01 | 0x02));
    assert(nvidia_power_ctrl_set_enable_bit(UW_EC_REG_CTGP_DB_ENABLE_BIT_DB_ENABLE, false) == 0);
    assert(ec[0x0743] == 0x00);

    puts("ec_defaults, adapter_type, fan_quiet, hwmon multi-model helpers, and nvidia cTGP/DB bounds passed");
    return 0;
}
"""
        source = (
            preamble
            + function(KEYBOARD, "uniwill_checked_ec_write")
            + function(KEYBOARD, "uniwill_ec_default_read_value")
            + function(KEYBOARD, "uniwill_ec_read_adapter_type")
            + function(KEYBOARD, "uniwill_get_fan_quiet")
            + function(KEYBOARD, "uniwill_set_fan_quiet")
            + function(KEYBOARD, "uniwill_ec_pwm_to_hwmon")
            + function(KEYBOARD, "uniwill_ec_read_fan_rpm")
            + function(KEYBOARD, "uniwill_ec_fan_pwm_reg")
            + function(NVIDIA, "nvidia_power_ctrl_effective_max")
            + function(NVIDIA, "nvidia_power_ctrl_checked_write")
            + function(NVIDIA, "nvidia_power_ctrl_write_bounded")
            + function(NVIDIA, "nvidia_power_ctrl_set_enable_bit")
            + main
        )
        with tempfile.TemporaryDirectory() as directory:
            c = pathlib.Path(directory) / "ec_optimizations.c"
            binary = pathlib.Path(directory) / "ec_optimizations"
            c.write_text(source)
            subprocess.run(
                [
                    "cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-parameter", "-Wno-unused-function",
                    str(c), "-o", str(binary),
                ],
                check=True,
            )
            subprocess.run([str(binary)], check=True)

    def test_regmap_multi_model_capability_guards(self):
        def block(name):
            m = re.search(
                r"static const struct uniwill_ec_regmap " + name + r" = \{(.*?)\n\};",
                QUIRKS,
                re.S,
            )
            self.assertIsNotNone(m, f"Missing regmap {name}")
            return m.group(1)

        for safe_fallback in (
            "default_uniwill_regmap",
            "generic_uniwill_regmap",
            "unsupported_non_tongfang_regmap",
            "wujie14p_regmap",
        ):
            body = block(safe_fallback)
            self.assertIn(".has_fan_quiet = 0", body)
            self.assertIn(".has_over_boost = 0", body)
            self.assertIn(".has_ec_defaults = 0", body)

        for verified_model in (
            "gm5hg0a_regmap",
            "gm5ixxa_regmap",
            "gm6ixxb_regmap",
            "gmxrgxx_regmap",
        ):
            body = block(verified_model)
            self.assertIn(".has_fan_boost = 1", body)
            self.assertIn(".has_over_boost = 1", body)
            self.assertIn(".has_fan_quiet = 1", body)
            self.assertIn(".has_ec_defaults = 1", body)
            self.assertIn(".reg_default_gaming_base = 0x0730", body)
            self.assertIn(".reg_temp_cpu = 0x043E", body)
            self.assertIn(".reg_fan2_rpm_hi = 0x046C", body)
            self.assertIn(".reg_fan2_rpm_lo = 0x046D", body)


if __name__ == "__main__":
    unittest.main()
