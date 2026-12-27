"""Exercise the real performance transactions and resume guards against a fault-injecting EC."""

import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
KEYBOARD = (ROOT / "src/uniwill_keyboard.h").read_text()
IOCTL = (ROOT / "src/tuxedo_io/tuxedo_io.c").read_text()


def function(source, name):
    match = re.search(r"^(?:static )?(?:int|bool|void) " + name + r"\([^;]*?\)\n\{", source, re.M)
    if not match:
        raise AssertionError(f"Function {name} missing")
    start = match.start()
    pos = match.end()
    depth = 1
    while depth:
        depth += (source[pos] == "{") - (source[pos] == "}")
        pos += 1
    return source[start:pos]


class PerformanceModeTests(unittest.TestCase):
    def test_transactions_startup_suspend_resume_and_tcc_compatibility(self):
        code = KEYBOARD[KEYBOARD.index("static DEFINE_MUTEX(uniwill_mechrevo_ec_lock);"):
                        KEYBOARD.index("static ssize_t perf_mode_show(")]
        code = code.replace(function(code, "uniwill_notify_platform_profile"),
                            "static void uniwill_notify_platform_profile(void) "
                            "{ assert(!ec_locked && !profile_locked); notifications++; }\n\n")
        setters = re.findall(r"static int uniwill_pprof_set\([^;]*?\)\n\{.*?\n\}\n", KEYBOARD, re.S)
        self.assertEqual(2, len(setters))
        setters[1] = setters[1].replace("uniwill_pprof_set", "uniwill_pprof_set_legacy")
        getters = re.findall(r"static int uniwill_pprof_get\([^;]*?\)\n\{.*?\n\}\n", KEYBOARD, re.S)
        self.assertEqual(2, len(getters))
        getters[1] = getters[1].replace("uniwill_pprof_get", "uniwill_pprof_get_legacy")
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
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define DEFINE_MUTEX(n) int n
#define EXPORT_SYMBOL(n)
#define READ_ONCE(n) (n)
#define WRITE_ONCE(n, v) ((n) = (v))
#define pr_err(...) ((void)0)
#define pr_warn(...) ((void)0)
#define pr_debug(...) ((void)0)
#define CONFIG_SUSPEND 1
#define PM_SUSPEND_ON 0
#define PM_SUSPEND_TO_IDLE 1
#define PM_SUSPEND_MEM 3
#define I8042_CMD_CTL_RCTR 0x0120
#define I8042_CMD_CTL_WCTR 0x1060
#define I8042_CMD_KBD_ENABLE 0x00ae
static int pm_suspend_target_state = PM_SUSPEND_ON;
static bool uniwill_s2idle_i8042_ctr_valid;
static unsigned char uniwill_s2idle_i8042_ctr;
static unsigned char fake_i8042_ctr = 0x65;
static bool fake_i8042_locked;
static int fake_i8042_fail_cmd;
static unsigned fake_i8042_wctr_calls, fake_i8042_kbd_enable_calls;
static void i8042_lock_chip(void) { assert(!fake_i8042_locked); fake_i8042_locked = true; }
static void i8042_unlock_chip(void) { assert(fake_i8042_locked); fake_i8042_locked = false; }
static int i8042_command(unsigned char *param, int cmd) {
    assert(fake_i8042_locked);
    if (cmd == fake_i8042_fail_cmd) return -EIO;
    if (cmd == I8042_CMD_CTL_RCTR) { *param = fake_i8042_ctr; return 0; }
    if (cmd == I8042_CMD_CTL_WCTR) { fake_i8042_ctr = *param; fake_i8042_wctr_calls++; return 0; }
    if (cmd == I8042_CMD_KBD_ENABLE) { fake_i8042_kbd_enable_calls++; return 0; }
    return -EINVAL;
}
#define UNIWILL_MODE_OFFICE_BIT 1
#define UNIWILL_MODE_GAMING_BIT 2
#define UNIWILL_MODE_TURBO_BIT 4
#define UNIWILL_MODE_CUSTOM_BIT 8
#define UW_EC_REG_CUSTOM_PROFILE 0x0727
#define DMI_SYS_VENDOR 1
#define DMI_BOARD_NAME 2
static const char *vendor = "MECHREVO", *board = "GM5HG0A";
static bool dmi_match(int field, const char *value) {
    return strcmp(field == DMI_SYS_VENDOR ? vendor : board, value) == 0;
}
struct uniwill_ec_regmap { u16 reg_perf_mode, reg_power_led; u8 supported_modes_mask; u8 has_fan_table; };
static struct uniwill_ec_regmap regmap = {0x0751, 0x07a5, 15, 1};
static const struct uniwill_ec_regmap *uniwill_get_active_regmap(void) { return &regmap; }
struct uniwill_device_features_t {
    bool uniwill_custom_profile_mode_needed;
    bool uniwill_has_double_pl4;
};
static struct uniwill_device_features_t uniwill_device_features = {true, false};
static struct uniwill_device_features_t *uw_feats = &uniwill_device_features;
static struct uniwill_device_features_t *uniwill_get_device_features(void) { return &uniwill_device_features; }
static u8 ec[65536];
static unsigned reads, writes, fail_read, fail_write, notifications;
static bool ec_locked, profile_locked;
static bool uniwill_mode_key_enabled, uniwill_suspend_light_valid;
static u8 uniwill_suspend_light;
static int uniwill_mode_key_pending;
static bool direct_fan_control_suspend;
static u8 direct_fan_control_current_value_fan0_suspend_save;
static u8 direct_fan_control_current_value_fan1_suspend_save;
struct work_struct { int unused; };
struct device { int unused; };
struct platform_device { int unused; };
struct platform_profile_handler { int unused; };
enum platform_profile_option {
    PLATFORM_PROFILE_QUIET, PLATFORM_PROFILE_BALANCED,
    PLATFORM_PROFILE_PERFORMANCE, PLATFORM_PROFILE_CUSTOM
};
enum uw_perf_profiles_v1 { PROFILE_POWERSAVE = 1, PROFILE_ENTHUSIAST, PROFILE_OVERBOOST };
static void mutex_lock(int *lock) { (void)lock; assert(!ec_locked); ec_locked = true; }
static void mutex_unlock(int *lock) { (void)lock; assert(ec_locked); ec_locked = false; }
static int atomic_dec_if_positive(int *value) { return *value ? --*value : -1; }
static void msleep(unsigned ms) { (void)ms; }
static int uniwill_read_ec_ram(u16 addr, u8 *value) {
    if (++reads == fail_read) return -EIO;
    *value = ec[addr]; return 0;
}
static int uniwill_write_ec_ram(u16 addr, u8 value) {
    ec[addr] = value;
    return ++writes == fail_write ? -EIO : 0;
}
static u32 uw_set_fan(u32 idx, u8 speed) { (void)idx; (void)speed; return 0; }
static void uniwill_leds_restore_state_extern(void) {}
static void uniwill_write_kbd_bl_enable(u8 enable) { (void)enable; }
static void uw_charging_priority_write_state(void) {}
static void uw_charging_profile_write_state(void) {}
static int uw_get_tdp_min(u8 index) { return index < 3 ? 5 : -EINVAL; }
static int uw_get_tdp_max(u8 index) { return index < 3 ? 100 : -EINVAL; }
"""
        main = r"""
static void reset(u8 mode, bool custom) {
    memset(ec, 0, sizeof(ec));
    ec[0x0751] = mode;
    ec[0x0726] = 0x35 | (custom ? 0x80 : 0);
    ec[0x0727] = 0x8b | (custom ? 0x40 : 0);
    ec[0x07a5] = 0xfc;
    reads = writes = fail_read = fail_write = notifications = 0;
    uniwill_perf_baseline_valid = false;
    uniwill_suspend_light_valid = false;
    direct_fan_control_suspend = false;
    regmap.supported_modes_mask = 15;
    regmap.has_fan_table = 1;
    vendor = "MECHREVO"; board = "GM5HG0A";
}
int main(void) {
    unsigned i;
    u8 previous[sizeof(ec)], mode;
    bool custom;
    enum platform_profile_option profile;
    /* Boot and cable handling must never force a preset or custom light. */
    reset(0xe0, false);
    uniwill_observe_perf_state();
    uniwill_set_custom_profile_mode(true);
    uniwill_set_custom_profile_mode(false);
    assert(writes == 0 && uniwill_perf_baseline_valid);
    assert(uniwill_cycle_perf_mode() == 0);
    assert(ec[0x0751] == 0x40 && (ec[0x07a5] & 3) == 1);
    assert(uniwill_cycle_perf_mode() == 0);
    assert(ec[0x0751] == 0x50 && (ec[0x07a5] & 3) == 2);
    assert(uniwill_cycle_perf_mode() == 0);
    assert(ec[0x0751] == 0xe0 && (ec[0x07a5] & 3) == 0);
    assert(ec[0x0726] == 0x35 && ec[0x0727] == 0x8b && (ec[0x07a5] & 0xfc) == 0xfc);
    /* A queued press is consumed once, with the same transactions. */
    uniwill_mode_key_enabled = true; uniwill_mode_key_pending = 3;
    uniwill_mode_key_work_fn(NULL);
    assert(ec[0x0751] == 0xe0 && uniwill_mode_key_pending == 0);
    /* Firmware may already have advanced before the notification. */
    reset(0xa0, false); uniwill_observe_perf_state(); ec[0x0751] = 0;
    assert(uniwill_cycle_perf_mode() == 0 && ec[0x0751] == 0 && (ec[0x07a5] & 3) == 1);
    assert(uniwill_cycle_perf_mode() == 0 && ec[0x0751] == 0x10);
    reset(0x40, true); uniwill_observe_perf_state();
    assert(uniwill_cycle_perf_mode() == 0 && ec[0x0751] == 0xe0);
    assert(ec[0x0726] == 0x35 && ec[0x0727] == 0x8b);
    /* Unknown/unreadable observations must not become default writes. */
    reset(0x20, false); uniwill_observe_perf_state();
    assert(!uniwill_perf_baseline_valid && writes == 0);
    assert(uniwill_cycle_perf_mode() == -EIO && writes == 0);
    for (i = 1; i <= 4; ++i) {
        reset(0xa0, false); fail_read = i;
        assert(uniwill_set_perf_mode_info(0, 1, false) == -EIO && writes == 0);
    }
    reset(0xa0, false); fail_read = 2;
    assert(uniwill_get_perf_mode_info(&mode, &custom) == -EIO);
    /* Roll back every changed byte, including a partially failed write. */
    for (i = 1; i <= 4; ++i) {
        reset(0xe0, false); memcpy(previous, ec, sizeof(ec)); fail_write = i;
        assert(uniwill_set_perf_mode_info(0, 1, true) == -EIO);
        assert(memcmp(previous, ec, sizeof(ec)) == 0 && notifications == 0);
    }
    reset(0xa0, false); memcpy(previous, ec, sizeof(ec)); fail_read = 5;
    assert(uniwill_set_perf_mode_info(0, 1, false) == -EIO);
    assert(memcmp(previous, ec, sizeof(ec)) == 0);
    /* Both kernel platform-profile APIs must avoid re-entering profile_lock. */
    reset(0xa0, false); profile_locked = true;
    assert(uniwill_pprof_set(NULL, PLATFORM_PROFILE_PERFORMANCE) == 0);
    assert(uniwill_pprof_set_legacy(NULL, PLATFORM_PROFILE_BALANCED) == 0);
    assert(notifications == 0 && ec[0x0751] == 0);
    profile_locked = false;
    assert(uniwill_pprof_get(NULL, &profile) == 0 && profile == PLATFORM_PROFILE_BALANCED);
    reset(0x20, false);
    assert(uniwill_pprof_get(NULL, &profile) == -EIO);
    assert(uniwill_pprof_get_legacy(NULL, &profile) == -EIO);
    /* TCC's old ABI uses the complete preset transaction and real errors. */
    reset(0xe0, true);
    assert(uw_set_performance_profile_v1(PROFILE_ENTHUSIAST) == 0);
    assert(ec[0x0751] == 0x40 && ec[0x0726] == 0x35 && ec[0x0727] == 0x8b && ec[0x07a5] == 0xfd);
    assert(uniwill_mechrevo_set_perf_profile(4) == 0 && (ec[0x0726] & 0x80) && (ec[0x0727] & 0x40));
    assert(uniwill_mechrevo_set_raw_mode(0) == 0 && (ec[0x0726] & 0x80));
    assert(uniwill_mechrevo_set_raw_mode(0x10) == 0 && !(ec[0x0726] & 0x80));
    assert(uniwill_mechrevo_set_raw_mode(0x20) == -EINVAL);
    assert(uniwill_mechrevo_set_raw_mode(0x100) == -EINVAL);
    regmap.supported_modes_mask &= ~UNIWILL_MODE_TURBO_BIT;
    assert(uniwill_mechrevo_set_perf_profile(3) == -EOPNOTSUPP);
    reset(0xa0, false); fail_read = 1;
    assert(uw_set_performance_profile_v1(PROFILE_OVERBOOST) == -EIO && writes == 0);
    /* Updating TDP on this model must not implicitly switch to turbo. */
    reset(0xa0, false);
    assert(uw_set_tdp(0, 45) == 0 && ec[0x0783] == 45 && ec[0x0751] == 0xa0 && writes == 1);
    assert(uw_set_tdp(0, 101) == -EINVAL && writes == 1);
    /* Resume restores only the observed light bit, preserving fresh PL4 state. */
    reset(0, false);
    assert(uniwill_save_custom_light() == 0 && writes == 0);
    ec[0x0727] = 0;
    assert(uniwill_restore_custom_light() == 0 && ec[0x0727] == 0 && writes == 0);
    reset(0, true);
    assert(uniwill_save_custom_light() == 0 && ec[0x0727] == 0x8b);
    ec[0x0727] = 0x85;
    assert(uniwill_restore_custom_light() == 0 && ec[0x0727] == 0xc5);
    reset(0, true); fail_read = 1;
    assert(uniwill_save_custom_light() == -EIO && writes == 0);
    assert(uniwill_restore_custom_light() == 0 && writes == 0);
    reset(0, true); assert(uniwill_save_custom_light() == 0);
    writes = 0; reads = 0; fail_read = 1;
    assert(uniwill_restore_custom_light() == -EIO && writes == 0);
    /* v4.26.1 resume guard: modern fan-table models must NOT write 0x0741. */
    reset(0xa0, false);
    assert(uniwill_keyboard_resume(NULL) == 0);
    assert(ec[0x0741] == 0x00 && writes == 0 && uniwill_mode_key_enabled);
    /* Legacy platforms without hardware fan table keep writing 0x0741 = 0x01. */
    reset(0xa0, false); vendor = "TUXEDO"; regmap.has_fan_table = 0;
    assert(uniwill_keyboard_resume(NULL) == 0);
    assert(ec[0x0741] == 0x01);
    /* Real TUXEDO machines retain their existing mode initialization. */
    reset(0, false); vendor = "TUXEDO";
    assert(!uniwill_mechrevo_native_mode_control());
    uniwill_set_custom_profile_mode(false);
    assert(ec[0x0727] == 0xcb && writes == 1);
    assert(uniwill_mechrevo_set_perf_profile(1) == -EOPNOTSUPP);
    /* s2idle i8042 CTR save & resume_early restore on GM5HG0A. */
    reset(0xa0, false);
    fake_i8042_ctr = 0x65; fake_i8042_fail_cmd = 0;
    fake_i8042_wctr_calls = fake_i8042_kbd_enable_calls = 0;
    pm_suspend_target_state = PM_SUSPEND_TO_IDLE;
    uniwill_s2idle_i8042_save();
    assert(uniwill_s2idle_i8042_ctr_valid && uniwill_s2idle_i8042_ctr == 0x65);
    fake_i8042_ctr = 0x61; /* simulate EC losing SYS bit across S0i3 */
    assert(uniwill_keyboard_resume_early(NULL) == 0);
    assert(!uniwill_s2idle_i8042_ctr_valid && !fake_i8042_locked);
    assert(fake_i8042_ctr == 0x65 && fake_i8042_wctr_calls == 1 && fake_i8042_kbd_enable_calls == 1);
    /* Calling resume_early a second time is a no-op. */
    assert(uniwill_keyboard_resume_early(NULL) == 0);
    assert(fake_i8042_wctr_calls == 1 && fake_i8042_kbd_enable_calls == 1);
    /* Non-s2idle (S3) and non-GM5HG0A must skip i8042 save/restore. */
    pm_suspend_target_state = PM_SUSPEND_MEM;
    uniwill_s2idle_i8042_save();
    assert(!uniwill_s2idle_i8042_ctr_valid);
    pm_suspend_target_state = PM_SUSPEND_TO_IDLE;
    vendor = "TUXEDO";
    uniwill_s2idle_i8042_save();
    assert(!uniwill_s2idle_i8042_ctr_valid);
    /* Failed RCTR on suspend must not leave stale saved state. */
    reset(0xa0, false);
    pm_suspend_target_state = PM_SUSPEND_TO_IDLE;
    fake_i8042_fail_cmd = I8042_CMD_CTL_RCTR;
    uniwill_s2idle_i8042_save();
    assert(!uniwill_s2idle_i8042_ctr_valid && !fake_i8042_locked);
    puts("performance transactions, resume guard, notification locks and fault recovery passed");
    return 0;
}
"""
        source = (preamble + function(KEYBOARD, "uniwill_mechrevo_native_mode_control") +
                  code + function(KEYBOARD, "uniwill_set_custom_profile_mode") +
                  "\n".join(setters + getters) +
                  function(KEYBOARD, "uniwill_s2idle_i8042_save") +
                  function(KEYBOARD, "uniwill_s2idle_i8042_restore") +
                  function(KEYBOARD, "uniwill_keyboard_resume_early") +
                  function(KEYBOARD, "uniwill_keyboard_resume") +
                  function(IOCTL, "uw_set_performance_profile_v1") +
                  function(IOCTL, "uw_set_tdp") + main)
        with tempfile.TemporaryDirectory() as directory:
            c = pathlib.Path(directory) / "performance.c"
            binary = pathlib.Path(directory) / "performance"
            c.write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-Wno-unused-parameter", "-Wno-unused-function",
                            "-Wno-sign-compare", str(c), "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True)


if __name__ == "__main__":
    unittest.main()
