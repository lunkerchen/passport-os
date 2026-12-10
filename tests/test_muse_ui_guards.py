"""Pairing presses carry the key-down time, and a pairing error is never hidden by a reply."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
ui = (ROOT / 'main/apps/muse/app_muse.cc').read_text()
muse = (ROOT / 'components/passport_muse/passport_muse.cc').read_text()

noise = (ROOT / 'components/passport_muse/sdk/noise_control.cpp').read_text()

# The wait starts once every line of the prompt is set; until then no press counts.
refresh = ui[ui.index('void refresh() {'):ui.index('void tick(')]
assert (refresh.index('s_stage_shown_us = INT64_MAX') < refresh.index('s_stage = state.stage')
        < refresh.index('ui_pixel_label_set_text(s_status')
        < refresh.index('ui_pixel_label_set_text(s_detail') < refresh.index('ui_pixel_label_set_text(s_action')
        < refresh.index('s_stage_shown_us = esp_timer_get_time() + kDrawUs'))


def cut(source, start, end):
    at = source.index(start)
    return source[at:source.index(end, at)]


code = (
    (ROOT / 'components/passport_muse/include/passport_muse.h').read_text()
    .replace('#pragma once', '').replace('#include "esp_err.h"', 'typedef int esp_err_t;')
    + r'''
#include <atomic>
#include <cassert>
#include <cstring>
#include <cstdio>
#include <initializer_list>
#include "muse_server_hosts.h"
#define ESP_LOGW(...) ((void)0)
#define NOISE_DEFAULT_HOST "hatch.metaaivm.com"
static char s_noise_host[256];
enum { BSP_BTN_UP, BSP_BTN_DOWN, BSP_BTN_OK };
enum app_btn_event_t { BTN_EVT_PRESS, BTN_EVT_RELEASE, BTN_EVT_CLICK, BTN_EVT_LONG };
static int64_t now_us; static int64_t esp_timer_get_time() { return now_us; }
static uint32_t lv_tick_get() { return 0; }
static passport_muse_snapshot_t view_;
void passport_muse_snapshot(passport_muse_snapshot_t *out) { *out = view_; }
void passport_muse_key(bool, bool) {}
void passport_muse_repair(void) {}
bool passport_muse_stop(void) { return true; }
esp_err_t passport_muse_start(void) { return 0; }
static std::atomic<int64_t> s_confirm_at{0};
static bool s_active = true, s_worker_running = true;
static uint32_t s_reply_revision; static size_t s_page_at, s_next_page;
static unsigned s_page_number; static bool s_page_dirty;
static passport_muse_stage_t s_stage;
'''
    + cut(ui, 'uint32_t s_repair_armed_until;', 'static const lv_image_colorkey_t')
    + cut(ui, 'bool pairing_problem(', '// The footer must not contradict')
    + cut(ui, 'void key(uint8_t button', '\n}\nextern const passport_app_t')
    + '\n' + cut(muse, 'extern "C" void passport_muse_confirm(', 'extern "C" void passport_muse_repair')
    + cut(noise, 'extern "C" void noise_ctrl_set_host(', 'extern "C" bool noise_ctrl_connect(')
    + r'''
int main() {
    view_.stage = s_stage = PASSPORT_MUSE_CONFIRM;
    s_stage_shown_us = 1000000;
    /* Down before the prompt is armed at 1 s, up after it: still an early press. */
    now_us = 900000; key(BSP_BTN_OK, BTN_EVT_PRESS, 0);
    now_us = 1200000; key(BSP_BTN_OK, BTN_EVT_CLICK, 0);
    int64_t at = s_confirm_at.exchange(0); assert(at == 1);
    now_us = 1500000; key(BSP_BTN_OK, BTN_EVT_PRESS, 0);
    now_us = 1600000; key(BSP_BTN_OK, BTN_EVT_CLICK, 0);
    assert(s_confirm_at.exchange(0) >= 1000000);
    /* Exactly on the limit is not after it. */
    now_us = 1060000; key(BSP_BTN_OK, BTN_EVT_PRESS, 0); key(BSP_BTN_OK, BTN_EVT_CLICK, 0);
    assert(s_confirm_at.exchange(0) == 1);
    /* The state says confirm but the screen doesn't yet. */
    s_stage = PASSPORT_MUSE_PAIRING; now_us = 1700000; key(BSP_BTN_OK, BTN_EVT_PRESS, 0);
    now_us = 1800000; key(BSP_BTN_OK, BTN_EVT_CLICK, 0); assert(s_confirm_at.exchange(0) == 1);
    s_stage = PASSPORT_MUSE_CONFIRM;
    /* Another page drawn over a pairing that still waits for its confirmation. */
    view_.stage = s_stage = PASSPORT_MUSE_CONNECTING; now_us = 1850000; key(BSP_BTN_OK, BTN_EVT_PRESS, 0);
    now_us = 1900000; key(BSP_BTN_OK, BTN_EVT_CLICK, 0); assert(s_confirm_at.exchange(0) == 1);
    view_.stage = s_stage = PASSPORT_MUSE_CONFIRM;
    /* A click with no key down (serial console) retries but can't confirm. */
    key(BSP_BTN_OK, BTN_EVT_CLICK, 0); assert(s_confirm_at.exchange(0) == 1);

    view_.reply_is_answer = true; strcpy(view_.reply, "hello"); view_.stage = PASSPORT_MUSE_REPLY;
    assert(reply_visible(view_));
    view_.stage = PASSPORT_MUSE_ERROR; strcpy(view_.detail, "雲端未連通"); assert(reply_visible(view_));
    strcpy(view_.detail, "賬號授權失效，請重新配對"); assert(!reply_visible(view_));
    /* Pairing again: the old reply neither covers the prompt nor takes its key. */
    for (auto stage : {PASSPORT_MUSE_PAIRING, PASSPORT_MUSE_PHONE_SETUP, PASSPORT_MUSE_CONFIRM}) {
        view_.stage = stage; assert(!reply_visible(view_));
    }
    now_us = 2000000; key(BSP_BTN_OK, BTN_EVT_PRESS, 0); key(BSP_BTN_OK, BTN_EVT_CLICK, 0);
    assert(s_confirm_at.exchange(0) == 1940000);

    noise_ctrl_set_host("hatch.example.com"); assert(!strcmp(s_noise_host, NOISE_DEFAULT_HOST));
    noise_ctrl_set_host(""); assert(!strcmp(s_noise_host, NOISE_DEFAULT_HOST));
}
''')
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'ui.cpp'
    path.write_text(code)
    subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-fsanitize=address,undefined',
                    '-I', str(ROOT / 'components/passport_muse/sdk'),
                    str(path), '-o', str(path.with_suffix(''))], check=True)
    subprocess.run([str(path.with_suffix(''))], check=True)
print('Muse pairing press time and pairing error visibility: PASS')
