#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
domain_filter_tool.py — Ekstrak & (opsional) filter domain/hostname secara interaktif.
Jalankan: python3 domain_filter_tool.py
Default: TANPA FILTER (hanya ekstrak domain/hostname).
"""

import re
import sys
from urllib.parse import urlparse

VERSION = "1.0"
AUTHOR  = "@b3l13v3"

BANNER = r"""
██████╗ ██████╗ ██╗     ██╗██████╗ ██╗   ██╗██████╗ 
██╔══██╗╚════██╗██║    ███║╚════██╗██║   ██║╚════██╗
██████╔╝ █████╔╝██║    ╚██║ █████╔╝██║   ██║ █████╔╝
██╔══██╗ ╚═══██╗██║     ██║ ╚═══██╗╚██╗ ██╔╝ ╚═══██╗
██████╔╝██████╔╝███████╗██║██████╔╝ ╚████╔╝ ██████╔╝
╚═════╝ ╚═════╝ ╚══════╝╚═╝╚═════╝   ╚═══╝  ╚═════╝ 
                                                    
        author {author} | versi {version}
""".format(author=AUTHOR, version=VERSION)

# Lebih stabil: pakai regex dulu agar aman dari "domain:username:password" (port non-digit)
HOST_RE = re.compile(
    r'(?:(?:https?|ftp)://)?'          # optional scheme
    r'(?:[^@\s/]+@)?'                  # optional userinfo
    r'(?P<host>\*?\.*(?:[A-Za-z0-9_-]+\.)+[A-Za-z]{2,})'  # host like a.b.tld (longer TLD ok)
    r'(?::(?P<port>\d+))?',            # optional :port (digit)
    re.IGNORECASE
)

IPV4_RE = re.compile(r'^\d{1,3}(?:\.\d{1,3}){3}$')
def _looks_ipv6(h: str) -> bool:
    return ':' in h and not h.count('.') == 3  # crude check

def is_ip(h: str) -> bool:
    return bool(IPV4_RE.match(h) or _looks_ipv6(h))

def _normalize_host(h: str) -> str:
    """Normalisasi host: lower, buang wildcard & trailing dot, unbracket IPv6."""
    h = h.strip().lower().rstrip('.')
    h = h.lstrip('*.')
    if h.startswith('[') and h.endswith(']'):  # [::1]
        h = h[1:-1]
    return h

def extract_host(line: str):
    """
    Ambil hostname (+port bila ada) dari satu baris bebas (URL/domain).
    - Aman untuk input combo semisal: domain.com:username:password
    - Tidak melempar ValueError saat port/IPv6 tidak valid.
    """
    s = line.strip()
    if not s or s.startswith("#"):
        return None

    # 1) Coba regex dulu (paling aman untuk combo)
    m = HOST_RE.search(s)
    if m:
        host = _normalize_host(m.group('host'))
        port = m.group('port')
        return (host, port if port else None)

    # 2) Fallback: urlparse dengan guard ValueError
    try:
        parsed = urlparse(s if re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*://', s) else '//' + s)
    except ValueError:
        return None  # baris aneh (mis-formed IPv6, dsb), lewati saja

    netloc = parsed.netloc
    if not netloc:
        return None

    # buang userinfo kalau ada
    if '@' in netloc:
        netloc = netloc.split('@', 1)[1]

    host = None
    port = None
    if netloc.startswith('['):  # IPv6
        i = netloc.find(']')
        if i != -1:
            host = netloc[1:i]
            rest = netloc[i+1:]
            if rest.startswith(':'):
                maybe_port = rest[1:].split(':', 1)[0]
                if maybe_port.isdigit():
                    port = maybe_port
        else:
            host = netloc  # malformed, biarkan apa adanya
    else:
        parts = netloc.split(':')
        if parts:
            host = parts[0]
        if len(parts) >= 2 and parts[1].isdigit():
            port = parts[1]

    if not host:
        return None
    host = _normalize_host(host)
    return (host, port)

def leftmost_label(host: str, strip_www: bool):
    """Ambil label paling kiri dari hostname. Opsi untuk menganggap 'www' bukan label depan."""
    if not host or is_ip(host):
        return None
    parts = host.split('.')
    if not parts:
        return None
    lm = parts[0]
    if strip_www and lm == 'www' and len(parts) > 1:
        lm = parts[1]
    return lm

def match_host(host: str, lm: str, *, mode: str, patterns, full: bool):
    """
    Return True jika 'host' lolos filter.
    - mode: equals|startswith|contains|regex
    - patterns: list[str] (kecuali regex → satu pola)
    - full: jika True, target = hostname penuh; kalau False, target = leftmost label
    """
    target = host if full else (lm or "")
    if mode == "regex":
        try:
            rgx = re.compile(patterns[0])
        except re.error as e:
            print(f"[ERR] Regex error: {e}", file=sys.stderr)
            sys.exit(2)
        return rgx.search(target) is not None

    for p in patterns:
        if mode == "equals" and target == p:
            return True
        if mode == "startswith" and target.startswith(p):
            return True
        if mode == "contains" and p in target:
            return True
    return False

def ask(prompt, *, default=None, validator=None, to_lower=False):
    while True:
        raw = input(prompt).strip()
        if not raw and default is not None:
            raw = default
        if to_lower:
            raw = raw.lower()
        if validator is None or validator(raw):
            return raw
        print("[!] Input tidak valid, coba lagi.")

def _clean_token(t: str) -> str:
    """
    Bersihkan token yang salah ketik, misal ': ojs' → 'ojs'.
    Hanya bersihkan leading punctuation/whitespace.
    """
    t = t.strip().lower()
    t = re.sub(r'^[\s:;,\|]+', '', t)
    return t

def main():
    print(BANNER)

    # 1) Input file
    in_path = ask("Masukkan path file input (daftar URL/domain): ")

    # 2) Terapkan filter?
    filt_on_choice = ask("Terapkan filter? [y/N] (default N): ", default="n", to_lower=True)
    apply_filter = (filt_on_choice in {"y", "yes"})

    mode = "equals"
    patterns = []
    full = False
    strip_www = True

    if apply_filter:
        print("\nPilih mode kecocokan:")
        print("  1) equals     (persis sama; cocok untuk 'ojs' di label depan)")
        print("  2) startswith (diawali; cocok untuk 'ojs', 'ojs1', 'ojs-abc')")
        print("  3) contains   (mengandung; substring)")
        print("  4) regex      (pola regex)")
        mode_map = {"1":"equals","2":"startswith","3":"contains","4":"regex"}
        mode_choice = ask("Mode [1-4] (default 1): ", default="1", validator=lambda x: x in {"1","2","3","4"})
        mode = mode_map[mode_choice]

        if mode == "regex":
            filt_raw = ask("Masukkan pola REGEX (contoh: ^(?:ojs[\\-_]?\\d+)$ ): ")
            patterns = [filt_raw]
        else:
            filt_raw = ask("Masukkan filter (boleh beberapa, pisahkan dengan koma; contoh: ojs,repo,digilib): ")
            patterns = []
            for piece in filt_raw.split(","):
                token = _clean_token(piece)
                if token:
                    patterns.append(token)
            if not patterns:
                print("[INFO] Filter kosong → beralih ke mode TANPA FILTER.")
                apply_filter = False

        if apply_filter:
            print("\nCakupan target matching:")
            print("  1) Leftmost label saja (default)")
            print("  2) Hostname penuh")
            scope_choice = ask("Pilih [1-2] (default 1): ", default="1", validator=lambda x: x in {"1","2"})
            full = (scope_choice == "2")

            strip_www_choice = ask("Abaikan 'www' sebagai label depan? [Y/n] (default Y): ", default="y", to_lower=True)
            strip_www = (strip_www_choice in {"y", "yes", ""})

    keep_port_choice = ask("Pertahankan port di output? [y/N] (default N): ", default="n", to_lower=True)
    keep_port = (keep_port_choice in {"y", "yes"})

    out_path = ask("Nama file output (default filtered.txt): ", default="filtered.txt")

    # Proses
    try:
        fin = open(in_path, "r", encoding="utf-8", errors="ignore")
    except Exception as e:
        print(f"[ERR] Gagal membuka input: {e}")
        sys.exit(1)

    try:
        fout = open(out_path, "w", encoding="utf-8")
    except Exception as e:
        print(f"[ERR] Gagal membuka output: {e}")
        sys.exit(1)

    seen = set()
    count_in = 0
    count_out = 0

    try:
        for line in fin:
            count_in += 1
            extracted = extract_host(line)
            if not extracted:
                continue
            host, port = extracted

            if not apply_filter:
                if is_ip(host):
                    # default: skip IP (bisa diubah bila diperlukan)
                    continue
                item = f"{host}:{port}" if (keep_port and port) else host
                if item not in seen:
                    seen.add(item)
                    fout.write(item + "\n")
                    count_out += 1
                continue

            # Mode FILTER AKTIF
            lm = leftmost_label(host, strip_www=strip_www)
            if not full and lm is None:
                # IP tanpa full-mode → lewati
                continue

            if match_host(host, lm, mode=mode, patterns=patterns, full=full):
                item = f"{host}:{port}" if (keep_port and port) else host
                if item not in seen:
                    seen.add(item)
                    fout.write(item + "\n")
                    count_out += 1
    finally:
        try:
            fin.close()
        except Exception:
            pass
        try:
            fout.close()
        except Exception:
            pass

    print(f"\n[OK] Diproses: {count_in} baris")
    print(f"[OK] Hasil   : {count_out} host")
    print(f"[OK] Output  : {out_path}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[!] Dibatalkan oleh user.")
