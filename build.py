#!/usr/bin/env python3
"""Tomba! Practice — reproducible build: source -> extension -> LDSYS -> EXE -> BIN -> xdelta.

  python3 build.py --clean "Tomba! (USA).bin"                    # v0.38.15-dev (variant "full", default)
  python3 build.py --clean "Tomba! (USA).bin" --variant qsfix    # v0.38.14-qsfix (no SAVE/LOAD menu slots)
  python3 build.py --clean "Tomba! (USA).bin" --mode reference   # rebuilds the original v0.38 byte for byte
                                                                 # (pipeline self-test, needs reference/)

Output in out/<name>/: .bin, .cue, .xdelta (from the clean image), extension map/elf and build_report.json.
"""
import argparse, hashlib, json, os, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'tools'))
import cdsector, psxdisc, vcdiff, r3000_lint, gamlz  # noqa: E402

# --variant: full = v0.38.15-dev (save-state slots SAVE/LOAD 1/2 in the menu); qsfix = v0.38.14-qsfix (without them)
VARIANTS = {
    'full': ("0.38.15-dev", 0x00380F00, []),
    'qsfix': ("0.38.14-qsfix", 0x00380E01, ['-DPRACTICE_NO_SLOTS=1']),
}
VERSION, BUILD_ID, VARIANT_CFLAGS = VARIANTS['full']

CLEAN_SHA1 = 'c259ec7ff6ef4163913991f4e4db2eff71702818'
CLEAN_SIZE = 280193760
V038_SHA1 = 'c73f55497b6335dfce3629c80a119eecd4b4dd43'

SECT, DATA = 2352, 2048
EXE_VMA, EXE_HDR = 0x80010000, 0x800

LDSYS_LBA = 96085
LDSYS_ORIG_SIZE = 0x1E18
LDSYS_RAM = 0x80097FA8
EXT_OFF = 0x1E18                  # extension offset inside LDSYS -> RAM 0x80099DC0 (right after the original LDSYS data;
                                  # the retail file already filled this area with the tail of its 4th sector)
EXT_RAM = LDSYS_RAM + EXT_OFF
RAM_LIMIT = 0x8009AFB0            # start of the EXE BSS
LDSYS_SIZE_FIELDS = (0x80077FB4, 0x800791A4)   # LoadRecord.arg and FILE_LINKS[0].size

SYSTEM_DIR_LBA, SYSTEM_DIR_SECTORS = 96089, 6
DUMMY_LBA = 105480

CAVE_CLEAR = (0x8001AD80, 0x8001AFE8)          # body of displayDebugScreen (dead code)
CFLAGS = ['--target=mipsel-unknown-none', '-march=mips1', '-mabi=32', '-mno-abicalls', '-fno-pic', '-G0',
          '-Oz', '-falign-functions=4', '-ffreestanding', '-fno-builtin', '-std=gnu89',
          '-fomit-frame-pointer',      # no $fp: ~16 bytes less per function
          '-mno-check-zero-division',  # no TEQ: the R3000A does not implement it (v0.37 bug)
          '-Wno-unused-command-line-argument']
GAME_SYMS = {
    'LOADED_AREA': 0x8009C610, 'LOADED_SECTION': 0x8009C612, 'LOADED_SPAWN_POINT': 0x8009C614,
    'setAreaModeFromSection': 0x8001CF7C, 'memcpy': 0x8005B7E0,
    'drawDebugText': 0x80023AA4, 'drawHudIfShown': 0x8004E3EC,
    'LoadImage': 0x8005EE18, 'ClearImage': 0x8005ECE8, 'StoreImage': 0x8005EE7C, 'DrawSync': 0x8005EB54,
}

# ---- input viewer icons: glyphs of the AREA00 dialogue font (the tutorial ones)
ICON_SOURCE = '/AREA00/D003.GAM;1'
ICON_GLYPHS = (79, 77, 101, 102, 92, 94, 83, 93)   # ↑ ↓ ← →  △ ○ × □   (12x16, 4 bpp)
ICON_W, ICON_H = 12, 16
ICON_BYTES = ICON_W * ICON_H // 2
# Stored inside Sony library functions the game never calls (no references in the EXE nor in the
# overlays): ReadTMD (0x800617F0, 684 bytes) and DumpDrawEnv (0x8005E468, 384 bytes).
ICON_DATA_A, ICON_DATA_A_SIZE = 0x800617F0, 684     # icons 0..6
ICON_DATA_B, ICON_DATA_B_SIZE = 0x8005E468, 384     # icon 7 + palette
ICONS_IN_A = 7
ICON_CLUT_ADDR = ICON_DATA_B + ICON_BYTES
# Palette: the dialogue box one (VRAM 352,483) with the controller colours on the symbols.
#  1-2 arrow, 6 button body, 7 cross, 8 triangle, 9 square, 10 circle, 11-13 borders, 14 arrow box background
# Two rows: 505 for the buttons (15 = corners, transparent) and 506 for the arrows
# (14 = beige box, 15 = its grey border, like the arrow of the dialogue box).
ICON_CLUT = (0x0000, 0x0400, 0x4A52, 0x1CE7, 0x35AD, 0x4210, 0x575D, 0x7C00,
             0x2B44, 0x699F, 0x109F, 0x1CE7, 0x4A52, 0x6FBF, 0x6FBF, 0x0000,
             0x0000, 0x0400, 0x4A52, 0x1CE7, 0x35AD, 0x4210, 0x575D, 0x7C00,
             0x2B44, 0x699F, 0x109F, 0x1CE7, 0x4A52, 0x6FBF, 0x6FBF, 0x35AD)


def extract_icons(raw):
    """The 8 icons (96 bytes each, rows of 6 bytes) extracted from the user's disc image."""
    lba, size = next((l, s) for n, l, s in psxdisc.iso_list(raw) if n == ICON_SOURCE)
    d = gamlz.decode(psxdisc.read_extent(raw, lba, size))
    w = d.find(b'WFM3')
    assert w >= 0, 'dialogue font not found in ' + ICON_SOURCE
    out = []
    for g in ICON_GLYPHS:
        gp = struct.unpack_from('<H', d, w + 144 + 2 * g)[0]
        cw, h = struct.unpack_from('<2H', d, w + gp)
        assert (cw * 4, h) == (ICON_W, ICON_H), (g, cw, h)
        out.append(d[w + gp + 8:w + gp + 8 + ICON_BYTES])
    return out


def sha1(b): return hashlib.sha1(b).hexdigest()
def run(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode:
        sys.exit('ERROR %s\n%s%s' % (' '.join(map(str, cmd)), r.stdout, r.stderr))
    return r.stdout + r.stderr


# ---------------------------------------------------------------- minimal ELF reader
def elf_sections(path):
    d = Path(path).read_bytes()
    shoff, = struct.unpack_from('<I', d, 0x20)
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', d, 0x2E)
    hdrs = [struct.unpack_from('<IIIIIIIIII', d, shoff + i * shentsize) for i in range(shnum)]
    stroff = hdrs[shstrndx][4]
    out = {}
    for name, typ, flags, addr, off, size, *_ in hdrs:
        n = d[stroff + name:d.index(b'\0', stroff + name)].decode()
        if typ == 1 and size and flags & 2:   # PROGBITS + ALLOC
            out[n] = (addr, d[off:off + size])
    return out


def elf_symbols(path):
    syms = {}
    for line in run(['llvm-nm', str(path)]).splitlines():
        p = line.split()
        if len(p) == 3:
            syms[p[2]] = int(p[0], 16)
    return syms


# ---------------------------------------------------------------- disc image
class Disc:
    def __init__(self, raw):
        self.raw = bytearray(raw)
        self.orig = bytes(raw)
        self.touched = set()

    def payload(self, lba):
        return bytes(self.raw[lba * SECT + 24:lba * SECT + 24 + DATA])

    def put(self, lba, payload, subheader_from=None):
        payload = bytes(payload).ljust(DATA, b'\0')
        old = bytearray(self.raw[lba * SECT:(lba + 1) * SECT])
        if subheader_from is not None:
            old[16:24] = subheader_from
        new = cdsector.build_sector(bytes(old), payload)
        if new != bytes(self.raw[lba * SECT:(lba + 1) * SECT]):
            self.raw[lba * SECT:(lba + 1) * SECT] = new
            self.touched.add(lba)

    def read_file(self, lba, size):
        return b''.join(self.payload(lba + i) for i in range((size + DATA - 1) // DATA))[:size]

    def write_file(self, lba, data):
        for i in range((len(data) + DATA - 1) // DATA):
            self.put(lba + i, data[i * DATA:(i + 1) * DATA])

    def dir_record(self, dir_lba, dir_size, name):
        """(lba, offset) of the directory record called name inside a directory extent."""
        for i in range((dir_size + DATA - 1) // DATA):
            d = self.payload(dir_lba + i); p = 0
            while p < DATA and d[p]:
                if d[p + 33:p + 33 + d[p + 32]] == name:
                    return dir_lba + i, p
                p += d[p]
        raise KeyError(name)

    def patch_record(self, rec, lba=None, size=None):
        sec, off = rec
        d = bytearray(self.payload(sec))
        if lba is not None:
            struct.pack_into('<I', d, off + 2, lba); struct.pack_into('>I', d, off + 6, lba)
        if size is not None:
            struct.pack_into('<I', d, off + 10, size); struct.pack_into('>I', d, off + 14, size)
        self.put(sec, d)


def msf_word(lba):
    lba += 150
    bcd = lambda x: (x // 10) << 4 | x % 10
    return bcd(lba // 4500) | bcd((lba // 75) % 60) << 8 | bcd(lba % 75) << 16


# ---------------------------------------------------------------- build steps
def build_extension(work, report):
    """Compiles src/*.c + header.S into one module linked at 0x80099DC0 (plus the .exeN sections)."""
    objs = []
    for c in ('practice_controls.c', 'practice_ui.c'):
        o = work / (c[:-2] + '.o')
        report.setdefault('compiler_warnings', []).extend(
            l for l in run(['clang', *CFLAGS, *VARIANT_CFLAGS, '-I', str(ROOT / 'src'), '-c', str(ROOT / 'src' / c), '-o', str(o)]).splitlines()
            if 'experimental' not in l and l.strip())
        objs.append(o)
    h = work / 'header.o'
    run(['clang', *CFLAGS, '-DPRACTICE_BUILD_ID=%#x' % BUILD_ID, '-c', str(ROOT / 'src' / 'header.S'), '-o', str(h)])
    elf = work / 'practice_ext.elf'
    syms_in = dict(GAME_SYMS, ICON_DATA_A=ICON_DATA_A, ICON_DATA_B=ICON_DATA_B, ICON_CLUT=ICON_CLUT_ADDR)
    defs = ['--defsym=%s=%#x' % kv for kv in syms_in.items()]
    run(['ld.lld', '-m', 'elf32ltsmip', '-T', str(ROOT / 'ld' / 'module.ld'), *defs, str(h), *objs,
         '-o', str(elf), '-Map', str(work / 'practice_ext.map')])
    blob = work / 'practice_ext.bin'
    run(['llvm-objcopy', '-O', 'binary', '-w', '--remove-section=.exe*', str(elf), str(blob)])
    syms = elf_symbols(elf)
    data = blob.read_bytes()
    assert syms['practiceHeader'] == EXT_RAM and data[:4] == b'TPRC'
    ta, tb = elf_sections(elf)['.text']        # code only: strings and data are not linted
    exe_code = {k: v for k, v in elf_sections(elf).items() if k.startswith('.exe')}
    return data, syms, elf, (ta, ta + len(tb)), exe_code


def build_hooks(work, defines):
    obj, elf = work / 'hooks.o', work / 'hooks.elf'
    run(['clang', *CFLAGS, *['-D%s=%s' % kv for kv in defines.items()], '-c', str(ROOT / 'src' / 'hooks.S'), '-o', str(obj)])
    run(['ld.lld', '-m', 'elf32ltsmip', '-T', str(ROOT / 'ld' / 'hooks.ld'), str(obj), '-o', str(elf)])
    return {k: v for k, v in elf_sections(elf).items() if k.startswith('.h_')}, elf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--clean', required=True, type=Path)
    ap.add_argument('--mode', choices=('reference', 'source'), default='source')
    ap.add_argument('--out', type=Path, default=ROOT / 'out')
    ap.add_argument('--name')
    ap.add_argument('--variant', choices=tuple(VARIANTS), default='full')
    a = ap.parse_args()
    global VERSION, BUILD_ID, VARIANT_CFLAGS
    VERSION, BUILD_ID, VARIANT_CFLAGS = VARIANTS[a.variant]

    raw = a.clean.read_bytes()
    if len(raw) != CLEAN_SIZE or sha1(raw) != CLEAN_SHA1:
        sys.exit('wrong base image: Tomba! (USA).bin with SHA-1 %s is required' % CLEAN_SHA1)
    name = a.name or ('Tomba_Practice_v0.38_reference' if a.mode == 'reference' else 'Tomba_Practice_v%s' % VERSION)
    outdir = a.out / name
    if outdir.exists():
        shutil.rmtree(outdir)
    outdir.mkdir(parents=True)
    work = outdir / 'build'; work.mkdir()
    report = {'name': name, 'mode': a.mode, 'clean_sha1': CLEAN_SHA1}
    disc = Disc(raw)

    exe_lba, exe_size = next((l, s) for n, l, s in psxdisc.iso_list(raw) if n == '/SCUS_942.36;1')
    exe = bytearray(disc.read_file(exe_lba, exe_size))
    clean_exe = bytes(exe)
    off = lambda v: EXE_HDR + v - EXE_VMA
    ldsys_orig = disc.read_file(LDSYS_LBA, LDSYS_ORIG_SIZE)

    # ---- extension and LDSYS contents
    if a.mode == 'reference':
        tail = (ROOT / 'reference' / 'v038_ldsys_tail.bin').read_bytes()
        ldsys = ldsys_orig + tail
        defines = dict(PRACTICE_SIG_ADDR='0x80099FB0', PRACTICE_SIG0='0x3C015052', PRACTICE_SIG1='0x34224331',
                       PRACTICE_ENTRY='0x8009A468', PRACTICE_HUD='0x8009A680', PRACTICE_AFTER_CAMERA='0', LEGACY_V038='1')
        code_ranges = [(0x80099FB0, 0x8009A458), (0x8009A468, 0x8009A784)]
        lint_blob, lint_vma = ldsys, LDSYS_RAM
    else:
        ext, syms, elf, text_rng, exe_code = build_extension(work, report)
        assert len(ldsys_orig) <= EXT_OFF
        ldsys = bytearray(ldsys_orig.ljust(EXT_OFF, b'\0')) + ext
        defines = dict(PRACTICE_SIG_ADDR='%#x' % EXT_RAM,
                       PRACTICE_SIG0='0x43525054', PRACTICE_SIG1='%#x' % BUILD_ID,
                       PRACTICE_ENTRY='%#x' % syms['practiceExtensionEntry'],
                       PRACTICE_HUD='%#x' % syms['practiceHudDrawWrapper'],
                       PRACTICE_AFTER_CAMERA='%#x' % syms['practiceAfterSectionCamera'], LEGACY_V038='0')
        code_ranges = [text_rng]
        lint_blob, lint_vma = ext, EXT_RAM
        report['extension'] = {'bytes': len(ext), 'sha1': sha1(ext), 'ram': [hex(EXT_RAM), hex(EXT_RAM + len(ext))],
                               'free_bytes_before_bss': RAM_LIMIT - 8 - (EXT_RAM + len(ext)),
                               'symbols': {k: hex(v) for k, v in sorted(syms.items(), key=lambda kv: kv[1])
                                           if k.startswith(('practice', '__'))}}
    n_sect = (len(ldsys) + DATA - 1) // DATA
    ldsys_size = n_sect * DATA
    ldsys = bytes(ldsys).ljust(ldsys_size, b'\0')
    assert LDSYS_RAM + ldsys_size <= RAM_LIMIT, 'LDSYS overlaps the BSS'
    assert n_sect <= 6, 'LDSYS > 6 sectors'

    # ---- lint R3000A
    errs, warns = r3000_lint.lint(lint_blob, lint_vma, code_ranges)
    report['r3000_lint'] = {'errors': errs, 'hilo_info': warns}
    if errs:
        sys.exit('R3000A lint:\n' + '\n'.join(errs))

    # ---- EXE hooks
    secs, hooks_elf = build_hooks(work, defines)
    c0, c1 = CAVE_CLEAR
    exe[off(c0):off(c1)] = bytes(c1 - c0)
    patched = []
    for sname, (addr, blob) in sorted(secs.items(), key=lambda kv: kv[1][0]):
        o = off(addr)
        exe[o:o + len(blob)] = blob
        patched.append({'section': sname, 'vma': hex(addr), 'bytes': len(blob)})
        err, _ = r3000_lint.lint(blob, addr)
        if a.mode == 'reference':
            # v0.38 defects that are reproduced on purpose
            report.setdefault('legacy_v038_defects', []).extend(err)
        elif err:
            sys.exit('lint %s: %s' % (sname, err))
    for f in LDSYS_SIZE_FIELDS:
        assert struct.unpack_from('<I', clean_exe, off(f))[0] == LDSYS_ORIG_SIZE
        struct.pack_into('<I', exe, off(f), ldsys_size)
    data_ranges = []
    if a.mode == 'source':
        # extension code placed in dead EXE functions
        hook_ranges = [(int(p['vma'], 16), int(p['vma'], 16) + p['bytes']) for p in patched]
        for sname, (addr, blob) in sorted(exe_code.items()):
            for a0, a1 in hook_ranges:
                if a0 < addr + len(blob) and addr < a1:
                    sys.exit('%s overlaps an EXE patch at %#x' % (sname, a0))
            err, _ = r3000_lint.lint(blob, addr)
            if err:
                sys.exit('lint %s: %s' % (sname, err))
            exe[off(addr):off(addr) + len(blob)] = blob
            data_ranges.append((off(addr), off(addr) + len(blob)))
            patched.append({'section': sname, 'vma': hex(addr), 'bytes': len(blob)})
        icons = extract_icons(raw)
        blob_a = b''.join(icons[:ICONS_IN_A])
        blob_b = icons[ICONS_IN_A] + struct.pack('<32H', *ICON_CLUT)
        assert len(blob_a) <= ICON_DATA_A_SIZE and len(blob_b) <= ICON_DATA_B_SIZE
        assert ICON_DATA_B + len(blob_b) <= 0x8005E508, 'the icons overlap .exe1'
        for addr, blob in ((ICON_DATA_A, blob_a), (ICON_DATA_B, blob_b)):
            exe[off(addr):off(addr) + len(blob)] = blob
            data_ranges.append((off(addr), off(addr) + len(blob)))
        report['input_icons'] = {'source': ICON_SOURCE, 'glyphs': ICON_GLYPHS,
                                 'sha1': sha1(b''.join(icons)), 'exe': [hex(ICON_DATA_A), hex(ICON_DATA_B)]}
    # nothing outside the expected ranges
    allowed = [(off(c0), off(c1))] + data_ranges + [(off(int(p['vma'], 16)), off(int(p['vma'], 16)) + p['bytes']) for p in patched] + \
              [(off(f), off(f) + 4) for f in LDSYS_SIZE_FIELDS]
    stray = [i for i in range(len(exe)) if exe[i] != clean_exe[i] and not any(s <= i < e for s, e in allowed)]
    assert not stray, 'unexpected EXE changes: %s' % stray[:8]
    report['exe_patches'] = patched
    disc.write_file(exe_lba, bytes(exe))

    # ---- move /SYSTEM out of the way of LDSYS (source mode only; v0.38 overwrote it)
    root_lba = struct.unpack_from('<I', disc.payload(16), 158)[0]
    if a.mode == 'source':
        new_lba = DUMMY_LBA
        sys_rec = disc.dir_record(root_lba, DATA, b'SYSTEM')
        dir_lba, dir_size = struct.unpack_from('<I', disc.payload(sys_rec[0]), sys_rec[1] + 2)[0], \
                            struct.unpack_from('<I', disc.payload(sys_rec[0]), sys_rec[1] + 10)[0]
        assert (dir_lba, dir_size) == (SYSTEM_DIR_LBA, SYSTEM_DIR_SECTORS * DATA)
        # no game file is loaded from the reused area
        links = [struct.unpack_from('<I', clean_exe, off(0x800791A0) + 8 * i)[0] for i in range(1060)]
        assert not set(msf_word(l) for l in range(DUMMY_LBA, DUMMY_LBA + SYSTEM_DIR_SECTORS)) & set(links)
        assert not any(disc.read_file(DUMMY_LBA, SYSTEM_DIR_SECTORS * DATA)), 'DUMMY.DAT is not empty'
        zzz_rec = disc.dir_record(root_lba, DATA, b'ZZZ')
        zzz_lba = struct.unpack_from('<I', disc.payload(zzz_rec[0]), zzz_rec[1] + 2)[0]
        dummy_rec = disc.dir_record(zzz_lba, DATA, b'DUMMY.DAT;1')
        dummy_size = struct.unpack_from('<I', disc.payload(dummy_rec[0]), dummy_rec[1] + 10)[0]
        for i in range(SYSTEM_DIR_SECTORS):
            src = disc.orig[(dir_lba + i) * SECT:(dir_lba + i + 1) * SECT]
            pl = bytearray(src[24:24 + DATA])
            if i == 0:   # the "." record points to itself
                assert pl[33] == 0 and struct.unpack_from('<I', pl, 2)[0] == dir_lba
                struct.pack_into('<I', pl, 2, new_lba); struct.pack_into('>I', pl, 6, new_lba)
            disc.put(new_lba + i, pl, subheader_from=src[16:24])
        disc.patch_record(sys_rec, lba=new_lba)
        disc.patch_record(dummy_rec, lba=DUMMY_LBA + SYSTEM_DIR_SECTORS, size=dummy_size - SYSTEM_DIR_SECTORS * DATA)
        # path tables (L little-endian, M big-endian; plus optional copies)
        pvd = disc.payload(16)
        pt_size = struct.unpack_from('<I', pvd, 132)[0]
        for fld, fmt in ((140, '<'), (144, '<'), (148, '>'), (152, '>')):
            pt_lba = struct.unpack_from(fmt + 'I', pvd, fld)[0]
            if not pt_lba:
                continue
            t = bytearray(disc.read_file(pt_lba, pt_size)); p = 0; hit = 0
            while p < pt_size:
                ln = t[p]
                if ln == 0:
                    break
                if t[p + 8:p + 8 + ln] == b'SYSTEM':
                    assert struct.unpack_from(fmt + 'I', t, p + 2)[0] == dir_lba
                    struct.pack_into(fmt + 'I', t, p + 2, new_lba); hit += 1
                p += 8 + ln + (ln & 1)
            assert hit == 1
            blk = bytearray(disc.payload(pt_lba))
            blk[:pt_size] = t
            disc.put(pt_lba, blk)
        report['system_dir_moved'] = {'from': dir_lba, 'to': new_lba,
                                      'dummy_dat': {'lba': DUMMY_LBA + SYSTEM_DIR_SECTORS, 'size': dummy_size - SYSTEM_DIR_SECTORS * DATA}}

    # ---- LDSYS and its ISO record
    disc.write_file(LDSYS_LBA, ldsys)
    sysdir_rec = disc.dir_record(root_lba, DATA, b'SYS')
    sysdir_lba = struct.unpack_from('<I', disc.payload(sysdir_rec[0]), sysdir_rec[1] + 2)[0]
    disc.patch_record(disc.dir_record(sysdir_lba, DATA, b'LDSYS.BIN;1'), size=ldsys_size)
    report['ldsys'] = {'lba': LDSYS_LBA, 'size': ldsys_size, 'sectors': n_sect,
                       'ram_end': hex(LDSYS_RAM + ldsys_size)}

    # ---- image verification
    out = bytes(disc.raw)
    assert len(out) == CLEAN_SIZE
    for l in sorted(disc.touched):
        assert cdsector.check_sector(out[l * SECT:(l + 1) * SECT]), 'bad EDC/ECC at LBA %d' % l
    files_clean = {n: (l, s) for n, l, s in psxdisc.iso_list(raw)}
    files_new = {n: (l, s) for n, l, s in psxdisc.iso_list(out)}
    report['iso_files'] = {'clean': len(files_clean), 'built': len(files_new)}
    if a.mode == 'source':
        assert set(files_new) == set(files_clean), 'the ISO lost files'
        for n, (l, s) in files_new.items():   # same contents except LDSYS/EXE/DUMMY
            if n in ('/SYS/LDSYS.BIN;1', '/SCUS_942.36;1', '/ZZZ/DUMMY.DAT;1'):
                continue
            assert (l, s) == files_clean[n] and psxdisc.read_extent(out, l, s) == psxdisc.read_extent(raw, *files_clean[n]), n
    assert psxdisc.read_extent(out, exe_lba, exe_size) == bytes(exe)
    got = psxdisc.read_extent(out, LDSYS_LBA, ldsys_size)
    assert got == ldsys

    # ---- output
    binp = outdir / (name + '.bin')
    binp.write_bytes(out)
    (outdir / (name + '.cue')).write_text('FILE "%s.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n' % name)
    delta = vcdiff.encode(raw, out)
    assert vcdiff.decode(raw, delta) == out, 'xdelta round trip failed'
    (outdir / (name + '.xdelta')).write_bytes(delta)
    report.update(bin_sha1=sha1(out), bin_size=len(out), exe_sha1=sha1(bytes(exe)),
                  xdelta={'bytes': len(delta), 'sha256': hashlib.sha256(delta).hexdigest()},
                  sectors_changed=sorted(l for l in range(len(out) // SECT)
                                         if out[l * SECT:(l + 1) * SECT] != raw[l * SECT:(l + 1) * SECT]))
    if a.mode == 'reference':
        report['matches_v038'] = sha1(out) == V038_SHA1
    (outdir / 'build_report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False))
    print(json.dumps({k: v for k, v in report.items() if k not in ('iso_files',)}, indent=1, ensure_ascii=False))
    if a.mode == 'reference' and not report['matches_v038']:
        sys.exit('FAILED: the reference build does not match v0.38')


if __name__ == '__main__':
    main()
