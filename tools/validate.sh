#!/usr/bin/env bash
set -euo pipefail

mode=--all
force=
for argument in "$@"; do
    case "${argument}" in
        --force) force=--force ;;
        *) mode="${argument}" ;;
    esac
done
repo_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"

usage() {
    echo "Usage: $0 [--all|--static|--firmware] [--force]" >&2
}

run_static_checks() {
    local actionlint_bin

    # This product fork intentionally omits the upstream repository's complete
    # bilingual documentation tree. Keep release-critical file, action pin,
    # secret and conflict checks without making absent upstream docs a blocker.
    python3 tools/check_repo.py --firmware-fork

    actionlint_bin="${ACTIONLINT_BIN:-}"
    if [[ -z "${actionlint_bin}" ]]; then
        actionlint_bin="$(command -v actionlint || true)"
    fi
    if [[ -z "${actionlint_bin}" || ! -x "${actionlint_bin}" ]]; then
        actionlint_bin="$(bash tools/install-actionlint.sh)"
    fi
    "${actionlint_bin}" -color .github/workflows/*.yml

    bash tools/test-host.sh ${force}
}

run_firmware_checks() {
    if ! command -v idf.py >/dev/null 2>&1; then
        echo "ERROR: idf.py is not available; activate ESP-IDF 5.5.3 first." >&2
        return 1
    fi

    # --force also discards the incremental build directory.
    if [[ -n "${force}" ]]; then
        rm -rf -- "${repo_root}/build-validate"
    fi
    python3 tools/run_cached.py ${force} --output build/FoloToy-AI-Passport-full.bin \
        firmware bash tools/validate.sh --firmware-build </dev/null
}

build_firmware() {
    local validation_build_dir="${repo_root}/build-validate"

    # Regenerate sdkconfig from the tracked defaults, as build.sh release does.
    rm -f -- "${validation_build_dir}/sdkconfig"
    SDKCONFIG_DEFAULTS="${repo_root}/sdkconfig.defaults" \
        idf.py -B "${validation_build_dir}" \
        -D "SDKCONFIG=${validation_build_dir}/sdkconfig" \
        -D PASSPORT_PUBLIC_RELEASE=ON -D PASSPORT_MUSE_USE_JOLLYBOT=ON build
    idf.py -B "${validation_build_dir}" merge-bin \
        -o "${validation_build_dir}/FoloToy-AI-Passport-full.bin"
    python3 tools/verify_firmware.py "${validation_build_dir}" --public
    mkdir -p "${repo_root}/build"
    install -m 0644 \
        "${validation_build_dir}/FoloToy-AI-Passport-full.bin" \
        "${repo_root}/build/FoloToy-AI-Passport-full.bin"
    echo "Firmware build: PASS"
}

cd "${repo_root}"
case "${mode}" in
    --all)
        run_static_checks
        run_firmware_checks
        ;;
    --static)
        run_static_checks
        ;;
    --firmware)
        run_firmware_checks
        ;;
    --firmware-build)
        build_firmware
        ;;
    *)
        usage
        exit 2
        ;;
esac
