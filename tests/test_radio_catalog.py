"""Compile and run the real radio catalog with deterministic HTTP/DNS fixtures."""
import os
import subprocess
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CJSON = ROOT / 'tests/vendor/cjson'
with tempfile.TemporaryDirectory(prefix='passport-radio-') as tmp:
    obj = Path(tmp) / 'json.o'
    exe = Path(tmp) / 'radio'
    subprocess.run(['cc', '-c', '-fsanitize=address,undefined', '-I'+str(CJSON),
                    str(CJSON / 'cJSON.c'), '-o', str(obj)], check=True)
    # The converter only; its label wrappers need LVGL.
    converter = (ROOT / 'main/ui/zh_tw_display.c').read_text().split('// Only the displayed copy')[0]
    source = Path(tmp) / 'zh_tw.c'
    source.write_text(converter.replace('#include "lvgl.h"\n', '#include <stddef.h>\ntypedef struct lv_obj_t lv_obj_t;\n'))
    display = Path(tmp) / 'zh_tw.o'
    subprocess.run(['cc', '-c', '-fsanitize=address,undefined', '-I'+str(ROOT / 'main/ui'),
                    str(source), '-o', str(display)], check=True)
    subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                    '-fsanitize=address,undefined', '-fno-omit-frame-pointer',
                    '-Itests/radio_mocks', '-Imain', '-I'+str(CJSON),
                    'tests/test_radio_catalog.cc', 'main/apps/radio/radio_catalog.cc',
                    str(obj), str(display), '-o', str(exe)], cwd=ROOT, check=True)
    subprocess.run([str(exe)]+sys.argv[1:], check=True)
