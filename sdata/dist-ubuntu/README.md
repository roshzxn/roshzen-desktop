# Ubuntu 26.04 (Resolute Raccoon) Support — ROSHZEN OS Edition

Ubuntu 26.04 provides Qt 6.10.2, PipeWire, Cargo, and core runtime dependencies via `apt`, with three upstream caveats:

1. **Hyprland:** Ubuntu's `apt` repo ships `0.53.3`, whereas `ii-p3drovfx` targets **Hyprland ≥ 0.56.1**. Build Hyprland from source (or use a newer PPA/binary) for full compositor API compatibility.
2. **Quickshell:** Not packaged in Ubuntu `apt`. Use `./sdata/dist-ubuntu/install-deps.sh --build-quickshell` (or `./setup-ii-p3drovfx.sh quickshell`) to build patched Quickshell from `quickshell-mirror/quickshell` with all 12 startup & memory patches applied.
3. **Matugen:** Not packaged in Ubuntu `apt`. Installed automatically via `cargo install matugen` by `install-deps.sh`.
4. **Firewall (`ii-tools` / ROSHZEN Tools):** If `ufw` is active, open TCP and UDP port `47210`:
   ```bash
   sudo ufw allow 47210/tcp && sudo ufw allow 47210/udp
   ```

## Usage

```bash
./sdata/dist-ubuntu/install-deps.sh --check              # inspect current readiness (no changes)
./sdata/dist-ubuntu/install-deps.sh --apt                # install Ubuntu runtime/build deps via apt
./sdata/dist-ubuntu/install-deps.sh --matugen            # install matugen via cargo
./sdata/dist-ubuntu/install-deps.sh --build-quickshell   # clone & build patched Quickshell into ~/.local
./sdata/dist-ubuntu/install-deps.sh --build-helpers      # build ii_link & Rust helpers locally
./sdata/dist-ubuntu/install-deps.sh --ufw                # allow 47210/tcp + 47210/udp in ufw
```
