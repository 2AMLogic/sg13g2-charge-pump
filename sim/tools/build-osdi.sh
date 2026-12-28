#!/usr/bin/env bash
# Build, or check, the OSDI (compiled Verilog-A) models named in sim/pdk.json.
#
#   sim/tools/build-osdi.sh          # fetch the pinned compiler and compile
#   sim/tools/build-osdi.sh --check  # exit 1 if a required .osdi is missing
#                                    # or ngspice cannot load it
#
# The PDK is located the same way the harness locates it (PDK_ROOT/PDK,
# SG13G2_PDK_PATH, or the built-in search roots). Output goes into that
# install's libs.tech/ngspice/osdi/; on a shared host, point it at a copy.
# Downloads are cached in $SG13G2_TOOLS_CACHE (default ~/.cache/sg13g2-tools).
#
# Compiler and libLLVM pins are taken from 2AMLogic/sg13g2-comparator's
# sim/tools/build-osdi.sh. Nothing is run before its sha256 matches.
set -euo pipefail

OPENVAF_TAG="v24.0.1mob"
OPENVAF_URL="https://github.com/OpenVAF/OpenVAF-Reloaded/releases/download/${OPENVAF_TAG}"
# The Linux release needs a libLLVM.so.21 that Ubuntu LTS does not ship.
LLVM_DEB_URL="https://apt.llvm.org/noble/pool/main/l/llvm-toolchain-21/libllvm21_21.1.8~++20251221032922+2078da43e25a-1~exp1~20251221153059.70_amd64.deb"
LLVM_DEB_SHA256="f1f058fff19f9d711c32b9efe5cd473dd2f0e7d5338d082fa5a25858322048cd"

SIM_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
die() { echo "build-osdi.sh: $*" >&2; exit 1; }

case "${1:-}" in
  "") check_only=0 ;;
  --check) check_only=1 ;;
  *) echo "usage: build-osdi.sh [--check]" >&2; exit 2 ;;
esac

# Line 1: variant directory. Following lines: required .osdi files.
resolved="$(PYTHONPATH="${SIM_DIR}" python3 -c '
from harness.pdk import find_pdk
pdk = find_pdk()
print(pdk.path, *pdk.osdi_files, sep="\n")
')" || die "could not locate the PDK"
mapfile_lines=()
while IFS= read -r line; do mapfile_lines+=("${line}"); done <<< "${resolved}"
PDK_DIR="${mapfile_lines[0]}"
REQUIRED=("${mapfile_lines[@]:1}")
[[ ${#REQUIRED[@]} -gt 0 ]] || die "sim/pdk.json names no 'osdi' files"

check_models() {
  local f missing=0 tmp
  for f in "${REQUIRED[@]}"; do
    [[ -f "${f}" ]] || { echo "build-osdi.sh: MISSING ${f}" >&2; missing=1; }
  done
  [[ ${missing} -eq 0 ]] || return 1
  command -v ngspice >/dev/null || { echo "build-osdi.sh: ngspice not on PATH" >&2; return 1; }
  tmp="$(mktemp -d)"
  {
    echo "* OSDI load check"
    echo "V1 a 0 1"
    echo "R1 a 0 1k"
    echo ".control"
    printf 'pre_osdi %s\n' "${REQUIRED[@]}"
    echo "op"
    echo "print v(a)"
    echo ".endc"
    echo ".end"
  } > "${tmp}/check.cir"
  if ! (cd "${tmp}" && ngspice -b check.cir > check.log 2>&1) \
      || grep -qiE "couldn't be loaded|error opening osdi" "${tmp}/check.log" \
      || ! grep -q "^v(a)" "${tmp}/check.log"; then
    echo "build-osdi.sh: ngspice could not load the models:" >&2
    cat "${tmp}/check.log" >&2
    rm -rf "${tmp}"
    return 1
  fi
  rm -rf "${tmp}"
  echo "build-osdi.sh: OK -- ${#REQUIRED[@]} OSDI models present and loadable"
}

if [[ ${check_only} -eq 1 ]]; then check_models; exit; fi

case "$(uname -s)/$(uname -m)" in
  Linux/x86_64)  platform=linux-x86_64;  sha=3297e32f68becf5e0d4709d7f731d7d26f87f88dc136041334677d3ab36279e3 ;;
  Darwin/arm64)  platform=macos-aarch64; sha=b59a6d7ffba0cdc2e3d3d27edb62d686cde72e7fbe9931f7bed6a4538c15e85e ;;
  Darwin/x86_64) platform=macos-x86_64;  sha=1635e728a81830326c06d4f81e96f2a8943e661b906d4046084c35ff7595f41e ;;
  *) die "no pinned compiler for $(uname -s)/$(uname -m)" ;;
esac

CACHE="${SG13G2_TOOLS_CACHE:-${HOME}/.cache/sg13g2-tools}"
mkdir -p "${CACHE}"

fetch() {  # url sha256 destination -- verified on every use, cached or not
  local got
  if [[ ! -f "$3" ]]; then
    echo "build-osdi.sh: fetching $1"
    curl -fsSL -o "$3.part" "$1"
    mv "$3.part" "$3"
  fi
  if command -v sha256sum >/dev/null; then got="$(sha256sum "$3")"; else got="$(shasum -a 256 "$3")"; fi
  got="${got%% *}"
  [[ "${got}" == "$2" ]] || { rm -f "$3"; die "sha256 mismatch for $1: expected $2, got ${got}"; }
}

asset="openvaf-r-${OPENVAF_TAG}-${platform}"
fetch "${OPENVAF_URL}/${asset}.tar.gz" "${sha}" "${CACHE}/${asset}.tar.gz"
rm -rf "${CACHE:?}/${asset}"
tar -xzf "${CACHE}/${asset}.tar.gz" -C "${CACHE}"
OPENVAF="${CACHE}/${asset}/bin/openvaf-r"
[[ -x "${OPENVAF}" ]] || die "${OPENVAF} missing after extraction"

llvm_path=""
if [[ "${platform}" == linux-x86_64 ]]; then
  command -v dpkg-deb >/dev/null || die "dpkg-deb is needed to unpack libLLVM 21"
  fetch "${LLVM_DEB_URL}" "${LLVM_DEB_SHA256}" "${CACHE}/libllvm21.deb"
  rm -rf "${CACHE:?}/libllvm21"
  dpkg-deb -x "${CACHE}/libllvm21.deb" "${CACHE}/libllvm21"
  llvm_path="${CACHE}/libllvm21/usr/lib/x86_64-linux-gnu"
elif command -v codesign >/dev/null; then
  # The macOS bundle's dylib signatures are stale; re-seal the verified bytes.
  for dylib in "${CACHE}/${asset}"/lib/*.dylib; do
    codesign -v "${dylib}" 2>/dev/null || codesign --force --sign - "${dylib}"
  done
fi

# Same sources and flags as the PDK's libs.tech/verilog-a/openvaf-compile-va.sh.
for out in "${REQUIRED[@]}"; do
  model="$(basename "${out}" .osdi)"
  case "${model}" in
    psp103|psp103_nqs) subdir=psp103 ;;
    *) subdir="${model}" ;;
  esac
  src="${PDK_DIR}/libs.tech/verilog-a/${subdir}"
  [[ -f "${src}/${model}.va" ]] || die "missing Verilog-A source ${src}/${model}.va"
  mkdir -p "$(dirname "${out}")"
  echo "build-osdi.sh: compiling ${model}.va -> ${out}"
  (cd "${src}" && LD_LIBRARY_PATH="${llvm_path}${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}" \
    "${OPENVAF}" -D__NGSPICE__ -o "${out}" "${model}.va")
done

check_models
