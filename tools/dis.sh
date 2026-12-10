#!/bin/sh
# dis.sh RAW.bin VMA_HEX  -> disassembly with real addresses
set -e
f="$1"; vma="$2"; t=$(mktemp -d)
cat > "$t/l.ld" <<EOF
SECTIONS { . = $vma; .text : { *(.data) } }
EOF
llvm-objcopy -I binary -O elf32-tradlittlemips "$f" "$t/r.o"
ld.lld -m elf32ltsmip -T "$t/l.ld" "$t/r.o" -o "$t/r.elf" 2>/dev/null
llvm-objdump -d -j .text --triple=mipsel --mcpu=mips2 "$t/r.elf" | sed 's/ <[^>]*>//g' | tail -n +7
rm -rf "$t"
