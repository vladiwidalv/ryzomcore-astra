#!/bin/bash
# Ryzom Core Astra: assemble the Windows client package for players, on the VM host.
#   build/bin of the Wine VS2008 build, the externals DLLs, the bnp packages of d1_client_patch.py --bnponly,
#   client_default.cfg of the code and deploy/client/client.cfg.
set -euo pipefail
WINE=${WINE:-/opt/ryzom/wine}
ROOT=${RC_HOST_ROOT:-/opt/ryzom/root}
DIST=${DIST:-/opt/ryzom/dist}
NAME=RyzomAstra
OUT=$DIST/$NAME
rm -rf "$OUT"; mkdir -p "$OUT/data" "$OUT/user"
# executables and drivers
cp "$WINE"/build/bin/ryzom_client_r.exe "$OUT/"
cp "$WINE"/build/bin/*.dll "$OUT/" 2>/dev/null || true
cp "$WINE"/build/bin/ryzom_client_patcher*.exe "$OUT/" 2>/dev/null || true
# third party DLLs
find "$WINE/2026q4_external_v90_x86" -path '*/bin/*' -iname '*.dll' -exec cp {} "$OUT/" \;
# debug builds of the externals are not needed (freetyped, gifd, luad...): keep the release names only
for f in "$OUT"/*d.dll "$OUT"/libcurl-d.dll; do
	[ -e "$f" ] || continue
	base=$(basename "$f"); rel="${base%d.dll}.dll"; [ "$base" = "libcurl-d.dll" ] && rel=libcurl.dll
	[ -e "$OUT/$rel" ] && rm -f "$f"
done
# Visual C++ 2008 runtime as a private side-by-side assembly next to the executable
cp -r "$WINE/toolchain_v90_prefix/drive_c/Program Files/Microsoft Visual Studio 9.0/VC/redist/x86/Microsoft.VC90.CRT" "$OUT/"
# data (hard links: same file system, no extra space)
cp -l "$ROOT"/pipeline/client_patch/bnp/*.bnp "$OUT/data/" 2>/dev/null || cp "$ROOT"/pipeline/client_patch/bnp/*.bnp "$OUT/data/"
ls "$ROOT"/pipeline/client_patch/bnp/*.snp >/dev/null 2>&1 && cp -l "$ROOT"/pipeline/client_patch/bnp/*.snp "$OUT/data/" || true
# configuration
cp "$ROOT/code/ryzom/client/client_default.cfg" "$OUT/"
cp "$ROOT/code/deploy/client/client.cfg" "$OUT/"
cp /etc/ssl/certs/ca-certificates.crt "$OUT/cacert.pem"
cat > "$OUT/README.txt" <<'EOF'
Ryzom Core Astra

1. Распакуйте архив в папку с коротким путём без пробелов, например C:\Games\RyzomAstra.
2. Запустите ryzom_client_r.exe.
3. Войдите под своим логином и паролем.
EOF
du -sh "$OUT"
cd "$DIST" && rm -f "$NAME.zip" && 7z a -tzip -mx=1 -mmt=on "$NAME.zip" "$NAME" > /dev/null
ls -la "$DIST/$NAME.zip"; sha256sum "$DIST/$NAME.zip" > "$DIST/$NAME.zip.sha256"; cat "$DIST/$NAME.zip.sha256"
