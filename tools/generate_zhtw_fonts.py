"""Convert the on-device CJK fonts to Traditional Chinese glyphs.

Flash has no room for both scripts, so Simplified glyphs are replaced, not kept.
Every label goes through zh_tw_display.c first; both use zh_tw_glyph_map.h, so
run generate_zhtw_glyph_map.py before this. `--check` verifies coverage only.
"""
from pathlib import Path
import hashlib, re, subprocess, sys, urllib.request
root = Path(__file__).resolve().parents[1]
BODY, TITLE, POMODORO = (root / p for p in (
    'main/fonts/buddy_font_16.c', 'main/fonts/ui_font_20.c', 'main/apps/pomodoro/pomodoro_font_20.c'))
CHARSET = root / 'tools/zhtw_body_charset.txt'
TOKEN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:[^"\\]|\\.)*"', re.S)
# Fixed titles whose localized wording is not a character-by-character conversion;
# tests/check_title_glyphs.py names any that are missing.
TITLE_EXTRA = '預錶'
SHA256 = '44a94b620f226edafdb675693a9bbeb6f51b050a0c3ca5c64c47be108d5be067'
URL = 'https://raw.githubusercontent.com/adobe-fonts/source-han-sans/release/OTF/TraditionalChinese/SourceHanSansTC-Normal.otf'

mapping = {chr(int(a, 16)): chr(int(b, 16)) for a, b in re.findall(
    r'\{0x(\w+), 0x(\w+)\}', (root / 'main/ui/zh_tw_glyph_map.h').read_text())}


def display(chars):
    return {mapping.get(c, c) for c in chars if ord(c) > 126}


def glyphs(path):
    return {chr(int(x, 16)) for x in re.findall(r'/\* U\+([A-Fa-f0-9]{4,6})', path.read_text())}


def literals(paths):
    found = set()
    for p in paths:
        if p.suffix not in {'.c', '.cc', '.h'} or re.search('font|frames|glyph_map', p.name):
            continue
        for m in TOKEN.finditer(p.read_text()):
            if m[0][0] == '"':
                found |= {c for c in m[0] if ord(c) > 126}
    return found


def required():
    body = set(CHARSET.read_text().replace('\n', ''))
    body |= literals([*root.glob('main/**/*'), *root.glob('components/passport_muse/*.cc')])
    stations = literals([root / 'main/apps/radio/radio_presets.h'])
    return {BODY: display(body), TITLE: display(stations) | display(TITLE_EXTRA), POMODORO: set()}


def check():
    bad = {p.name: ''.join(sorted(need - glyphs(p))) for p, need in required().items() if need - glyphs(p)}
    if bad:
        sys.exit(f'Missing display glyphs {bad}; run tools/generate_zhtw_fonts.py')
    print('Traditional Chinese font coverage: PASS')


def generate():
    font = root / '.cache/fonts/SourceHanSansTC-Normal.otf'
    if not font.exists():
        font.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(URL, timeout=60) as response:
            font.write_bytes(response.read())
    if hashlib.sha256(font.read_bytes()).hexdigest() != SHA256:
        sys.exit('Source Han Sans TC font checksum mismatch')
    for p, need in required().items():
        old = p.read_text()
        wanted = need if p == BODY else need | display(glyphs(p))
        size, bpp = (re.search(rf'{k}: (\d+)', old)[1] for k in ('Size', 'Bpp'))
        cmd = ['npx', '--yes', 'lv_font_conv@1.5.3', '--font', str(font), '--range', '0x20-0x7e',
               '--symbols', ''.join(sorted(wanted)), '--size', size, '--bpp', bpp, '--format', 'lvgl',
               '--no-compress', '--no-prefilter', '--no-kerning', '--lv-include', 'lvgl.h',
               '--lv-font-name', p.stem, '-o', str(p)]
        fallback = re.search(r'\.fallback\s*=\s*&(\w+)', old)
        if fallback:
            cmd += ['--lv-fallback', fallback[1]]
        subprocess.run(cmd, check=True, timeout=300)
        # The converter records its command line; keep machine paths out of git.
        p.write_text(p.read_text().replace(str(root) + '/', ''))
        print(p.stem, len(wanted))


if __name__ == '__main__':
    if '--check' not in sys.argv:
        generate()
    check()
