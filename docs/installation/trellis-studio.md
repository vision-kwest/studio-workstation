# TRELLIS Studio on Ubuntu 24.04

[Studio 3.23.0](https://github.com/yoslo59/TRELLIS-Studio/tree/a77d36153206d176a4540a1746c7c87e1a93d11e) is a community application that combines Microsoft TRELLIS.2 with UniRig. The Linux build is a preview. Use an NVIDIA A10G for the full workflow. A T4 supports Workshop and MCP. Upstream marks T4 generation experimental and skips UniRig.

## Install once per workstation

Run from the repository root as the desktop user with writable EFS and no active Studio jobs. The commands are independent of system startup and DCV. Check free disk before starting. Upstream requires 60 GiB free for a fresh full install and recommends 80 GiB. Check swap on a 16 GiB host. Keep other GPU workloads idle during generation.

```bash
findmnt -T /studio
df -h "$HOME"
free -h
nvidia-smi
bash scripts/trellis/prerequisites.sh
bash scripts/trellis/install.sh
bash scripts/mcp/install.sh --trellis-only
```

Prerequisites include Git, curl, xz, Python 3, build-essential, iproute2 and an NVIDIA driver compatible with CUDA 12.8. The first script checks downloaded archives against the repository manifest and extracts a private Node.js 22, Blender 5.2 LTS and CUDA 12.8 build toolchain. The existing driver, Blender selection and ComfyUI environment stay in place. Source archives come from the Node.js distribution, the Blender mirror at dotsrc.org and NVIDIA's CUDA redistributables.

The second script checks out the pinned release, links model storage and runs the upstream installer. Read the DINOv3 terms at its prompt. Only after acceptance may you supply `--accept-dinov3-license` for unattended installation. To try the viewer and MCP without GPU packages, generation models or rigging, use `--workshop-only` instead. Run the full installer later on a compatible GPU.

## Generate, rig and inspect

```bash
studio env
TRELLIS
OPENCODE mcp list
```

For a headless session use `TRELLIS --no-browser`. The UI and REST API use 127.0.0.1 port 7860. The HTTP MCP endpoint uses port 7861 at /mcp. OpenCode runs the separate stdio bridge through `TRELLIS mcp`. Restart OpenCode after registering. Its first listing may still be pending. Check `studio_status` and `list_profiles` before queuing work.

The optional High Detail GUI workflow has separate requirements. On the tested A10G installation, `list_profiles` reported no available generation profiles. The base Linux worker can still process one image directly. Choose a fresh output directory under an existing project. The worker runs outside the Studio queue, so keep the queue idle.

```bash
TRELLIS generate "$HOME/reference.png" /studio/projects/example/first-pass
TRELLIS generate "$HOME/reference.png" /studio/projects/example/detail-pass 1024
```

Choose one command per run. The default `512` preset targets 60,000 triangles with a 1024 × 1024 texture. The `1024` preset targets 250,000 triangles with a 2048 × 2048 texture. Both use 12 steps, seed 42 and a nominal height of 1.7 m. The directory contains the input, settings, status and, on success, model.glb and result.json. Verify the scale before production use. Additional views are useful for visual checks. This command uses a single input.

Import model.glb in Workshop or use the [MCP tools](mcp.md) in order.

1. Call `upload_source` with the absolute GLB path in `file_path`. Pass the upload ID to `import_model` in `source.upload_id`.
2. Poll `get_model` until the import finishes. Confirm automatic rigging is available. Call `rig_model` with the imported `model_id` and `settings.automatic` set to true. Poll the new model ID until its state is `done`.
3. Call `export_models` with the rigged ID in `package.ids` and `package.target` set to `glb`. Pass the export ID to `get_export` and fetch its `download_url` when ready. Even a single model arrives as a ZIP. Save the enclosed `model.glb` under a distinct name on EFS.
4. Inspect the mesh, joints, skin weights and deformation in Blender. The default automatic rig export contains no animation clips.

## Storage and recovery

- The dependency archives live in `/studio/apps/trellis-studio/deps`. The pinned generation and UniRig weights live under `/studio/models/trellis/<revision>`.
- Each workstation has its own checkout, virtual environments, builds and jobs under `~/.local/share/trellis-studio`. Upstream also uses `~/.local/share/trellis-unirig`. These survive a stop. Export projects to EFS before destroying a workstation.
- The shared `/studio/bin/TRELLIS` resolves the local current link. Run setup on every host where you want to use it. A shared OpenCode registration by itself cannot install a GPU runtime.
- Stop Studio with `TRELLIS stop`. Inspect local logs under the current checkout and run `TRELLIS verify` or `TRELLIS verify --workshop-only`. After a successful full installation, rerunning the installer verifies the selected build and refreshes the launcher. An interrupted first install may still require the full disk-space allowance on retry. Back up local work before upgrading.
- To roll back, stop Studio, restore the previous local current link and launcher if applicable, then restore the OpenCode backup created during registration or remove only studio-trellis. Preserve shared weights and projects.
