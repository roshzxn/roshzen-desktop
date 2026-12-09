#!/usr/bin/env bash
# Ubuntu 26.04 (Resolute) bootstrapper & patched Quickshell builder for ROSHZEN OS / ii-p3drovfx.

set -euo pipefail

REPO_ROOT="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/../.." >/dev/null 2>&1 && pwd)"
QS_BUILD_DIR="$REPO_ROOT/dots/.config/quickshell/ii/scripts/quickshell-build"
PREFIX="${QS_INSTALL_PREFIX:-$HOME/.local}"

DO_CHECK=false
DO_APT=false
DO_MATUGEN=false
DO_QS=false
DO_HELPERS=false
DO_UFW=false

usage() {
    cat <<'EOF'
Usage: install-deps.sh [options]

Options:
  --check             Check Ubuntu 26.04 dependencies & versions (read-only)
  --apt               Install runtime and Qt6/Wayland build packages via apt
  --matugen           Install matugen via cargo if missing
  --build-quickshell  Clone pinned Quickshell, apply ii patches, build into --prefix
  --build-helpers     Build ii_link and Rust helpers locally with cargo
  --ufw               Open port 47210 (TCP + UDP) in ufw for ROSHZEN / ii-tools
  --all               Run --apt --matugen --build-quickshell --build-helpers --ufw
  --prefix DIR        Install prefix for Quickshell (default: ~/.local)
  -h, --help          Show this help
EOF
}

if (($# == 0)); then
    DO_CHECK=true
fi

while (($# > 0)); do
    case "$1" in
        --check) DO_CHECK=true ;;
        --apt) DO_APT=true ;;
        --matugen) DO_MATUGEN=true ;;
        --build-quickshell) DO_QS=true ;;
        --build-helpers) DO_HELPERS=true ;;
        --ufw) DO_UFW=true ;;
        --all) DO_APT=true; DO_MATUGEN=true; DO_QS=true; DO_HELPERS=true; DO_UFW=true ;;
        --prefix)
            shift
            PREFIX="${1:?--prefix requires a directory}"
            ;;
        -h|--help) usage; exit 0 ;;
        *)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
    shift
done

APT_RUNTIME=(
    python3-gi python3-dbus python3-pil fd-find git zip unzip bluez jq curl
    ffmpeg socat poppler-utils adb scrcpy rclone
    wl-clipboard cliphist playerctl brightnessctl fuzzel wlogout hypridle hyprlock
    grim slurp imagemagick
    qt6-wayland qml6-module-qt5compat-graphicaleffects qml6-module-qtmultimedia qml6-module-qtpositioning
    qml6-module-org-kde-syntaxhighlighting
)

APT_BUILD=(
    cmake ninja-build g++ pkg-config extra-cmake-modules
    qt6-base-dev qt6-base-private-dev qt6-declarative-dev qt6-declarative-private-dev
    qt6-svg-dev qt6-shadertools-dev qt6-wayland-dev
    libwayland-dev wayland-protocols libxkbcommon-dev libpipewire-0.3-dev
    libdrm-dev libgbm-dev libjemalloc-dev libpolkit-agent-1-dev libpam0g-dev
    libcli11-dev libvulkan-dev spirv-tools libglib2.0-dev cargo rustc
)

run_check() {
    echo ":: Ubuntu / ROSHZEN OS Dependency Check"
    if [[ -r /etc/os-release ]]; then
        grep -E '^(PRETTY_NAME|VERSION_ID)=' /etc/os-release || true
    fi
    if command -v hyprland >/dev/null 2>&1; then
        echo "  hyprland:   $(hyprland --version | head -n 1)"
    else
        echo "  hyprland:   not installed (Ubuntu 26.04 apt provides 0.53.3; >= 0.56.1 recommended)"
    fi
    if command -v qs >/dev/null 2>&1 || command -v quickshell >/dev/null 2>&1; then
        echo "  quickshell: $({ qs --version || quickshell --version; } 2>/dev/null | head -n 1)"
    else
        echo "  quickshell: not installed (run --build-quickshell)"
    fi
    if command -v matugen >/dev/null 2>&1; then
        echo "  matugen:    $(matugen --version 2>/dev/null | head -n 1)"
    else
        echo "  matugen:    not installed (run --matugen)"
    fi
    echo "  cargo:      $(command -v cargo || echo missing)"
    echo "  deps.py:    $(python3 "$REPO_ROOT/dots/.config/quickshell/ii/scripts/deps/deps.py" env 2>/dev/null || echo error)"
    python3 "$REPO_ROOT/dots/.config/quickshell/ii/scripts/deps/deps.py" status | awk -F'\t' '{printf "  %-10s %-24s %-12s %s\n", $1, $2, $3, $6}'
}

run_apt() {
    command -v apt-get >/dev/null 2>&1 || { echo "apt-get not found" >&2; exit 1; }
    echo ":: Installing Ubuntu packages via apt-get"
    sudo apt-get update
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${APT_RUNTIME[@]}" "${APT_BUILD[@]}"
}

run_matugen() {
    if command -v matugen >/dev/null 2>&1; then
        echo ":: matugen already installed: $(matugen --version)"
        return 0
    fi
    command -v cargo >/dev/null 2>&1 || { echo "cargo is required to install matugen" >&2; exit 1; }
    echo ":: Installing matugen via cargo"
    cargo install matugen --locked
}

run_build_quickshell() {
    # shellcheck source=/dev/null
    source "$QS_BUILD_DIR/revision"
    local work
    work="$(mktemp -d "${TMPDIR:-/tmp}/roshzen-quickshell-XXXXXX")"
    trap 'rm -rf "$work"' RETURN

    echo ":: Cloning Quickshell @ $QS_COMMIT"
    git clone --filter=blob:none --no-checkout https://github.com/quickshell-mirror/quickshell.git "$work/src"
    git -C "$work/src" checkout "$QS_COMMIT"

    echo ":: Applying ii-p3drovfx patches"
    for p in "$QS_BUILD_DIR"/patches/*.patch; do
        [[ -f "$p" ]] || continue
        echo "   -> $(basename "$p")"
        git -C "$work/src" apply "$p"
    done

    echo ":: Configuring & building Quickshell -> $PREFIX"
    cmake -B "$work/build" -S "$work/src" -G Ninja \
        -DCMAKE_BUILD_TYPE=RelWithDebInfo \
        -DCMAKE_INSTALL_PREFIX="$PREFIX" \
        -DCRASH_HANDLER=OFF \
        -DX11=OFF \
        -DI3=OFF \
        -DSERVICE_GREETD=OFF
    cmake --build "$work/build" -j"$(nproc)"
    cmake --install "$work/build"
    echo ":: Installed Quickshell to $PREFIX/bin/qs"
}

run_build_helpers() {
    echo ":: Building ii_link and Rust helpers"
    (cd "$REPO_ROOT/dots/.config/quickshell/ii/scripts/iiLink/ii_link_src" && cargo build --release)
    bash "$REPO_ROOT/dots/.config/quickshell/ii/scripts/rust-helpers.sh" build || true
}

run_ufw() {
    if command -v ufw >/dev/null 2>&1 && sudo ufw status | grep -q "Status: active"; then
        echo ":: Opening port 47210/tcp and 47210/udp for ROSHZEN Tools (ii link)"
        sudo ufw allow 47210/tcp
        sudo ufw allow 47210/udp
    else
        echo ":: ufw not active; skipping firewall rules"
    fi
}

if [[ "$DO_CHECK" == true ]]; then run_check; fi
if [[ "$DO_APT" == true ]]; then run_apt; fi
if [[ "$DO_MATUGEN" == true ]]; then run_matugen; fi
if [[ "$DO_QS" == true ]]; then run_build_quickshell; fi
if [[ "$DO_HELPERS" == true ]]; then run_build_helpers; fi
if [[ "$DO_UFW" == true ]]; then run_ufw; fi
