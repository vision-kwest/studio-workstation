# MCP control for Blender, ComfyUI, TRELLIS Studio and Unity

[Issue #184](https://github.com/vision-kwest/studio-workstation/issues/184) connects the installed creative applications to OpenCode. OpenCode owns the MCP connections and executes tool calls; Ollama serves the selected model. No separate MCP installation inside Ollama is required.

This integration reuses the shared applications, projects and uppercase wrappers. The MCP processes run on the workstation with OpenCode; application connections stay local. It adds no AWS resource, inbound security-group rule, boot service or DCV readiness prerequisite.

## Install on a workstation

Run from this repository's root as the ordinary desktop user, after the [shared application setup](README.md) is complete. `/studio` must be mounted and writable, the selected OpenCode executable must be installed, and Python virtual-environment support must be available. The installer needs network access to obtain the pinned packages.

```bash
studio env
findmnt -T /studio
OPENCODE --version
bash scripts/mcp/install.sh
```

The installer detects `/studio/apps/blender/current/blender` and `/studio/apps/comfy-desktop/current/Comfy-Desktop.AppImage`, stages their MCP packages under `/studio/apps/mcp` and registers their global OpenCode connections. It also registers the built-in TRELLIS Studio bridge when `/studio/bin/TRELLIS` is executable. It skips missing applications and leaves installation of the apps, models and project assets to their respective setup steps.

Unity needs one additional setup operation for each project. Save and close that project's Editor, then supply the real project path:

```bash
bash scripts/mcp/install.sh --unity-project "/studio/projects/unity/MyProject"
```

Use the existing native Unity CLI **1.0.0** and Pipeline package **1.0.1**. The project must use a compatible Unity 6 Editor. Hub sign-in and licensing remain the normal local Unity steps; this setup does not replace them.

Restart OpenCode after configuration changes. Launch the application you intend to control, then inspect the connection:

```bash
OPENCODE mcp list
```

OpenCode's `/mcps` view also shows server state. A successful MCP connection establishes protocol communication; perform an application operation before calling the integration accepted.

## Pinned components and ownership

| Application | MCP name | Components | Application-side activation |
|---|---|---|---|
| Blender | `studio-blender` | `mcp-for-blender==2.4.0` and its bundled addon | `BLENDER` enables the addon for that session |
| ComfyUI | `studio-comfy` | Official `comfy-mcp==0.11.0` and `comfy-cli==1.29.0` | Start the selected existing backend through `COMFY` |
| TRELLIS Studio | `studio-trellis` | Upstream `trellis_mcp.py` over stdio via `TRELLIS mcp` | Start `TRELLIS` before calling tools |
| Unity | `studio-unity` in each project's config | Existing Unity CLI `1.0.0`, project package `com.unity.pipeline` `1.0.1` | Open the prepared project in its Editor |

Blender's package requires MCP Python SDK **1.x**; the selected Comfy MCP uses SDK **2.x**. They have separate virtual environments with full resolved versions in [blender-requirements.txt](../../scripts/mcp/blender-requirements.txt) and [comfy-requirements.txt](../../scripts/mcp/comfy-requirements.txt). Do not install either bridge into ComfyUI's model environment or Blender's bundled Python. Launching OpenCode does not upgrade packages.

Rerunning the installer reuses a completed environment when its recorded dependency pins match and `pip check` succeeds. It refuses to modify a selected environment with different or incomplete pins; an inactive partial installation can be retried before selection.

| Location | Purpose |
|---|---|
| `/studio/apps/mcp/blender/2.4.0/venv` | Shared Blender MCP executable and dependencies |
| `/studio/apps/mcp/blender/current/addon.py` | Addon bundled with the selected MCP release |
| `/studio/apps/mcp/blender/blender-prepare.py` | Small session preparation helper |
| `/studio/apps/mcp/comfy/current/venv` | Shared Comfy MCP and CLI environment |
| `/studio/apps/mcp/comfy/comfy-mcp` | Connection helper for the selected Desktop backend |
| `/studio/apps/opencode/config/opencode.json` or `opencode.jsonc` | Shared OpenCode configuration used by fresh profiles |
| Blender user scripts directory | Local copy of the Blender addon |
| Unity project's `Packages` directory | Native project package manifest and lock |
| Local HOME/XDG directories | Credentials, app preferences, process state and caches |

The installer updates `OPENCODE`; its wrapper links a missing local configuration to the shared file, using `opencode.jsonc` when the shared JSON file is unavailable. A fresh local profile can therefore reuse the registered shared servers. An existing private `opencode.json` or `opencode.jsonc` remains local; rerun the installer on that workstation to register the servers in its configuration. An explicit `OPENCODE_CONFIG_DIR` is also registered. The installer uses OpenCode's native `mcp add` command to retain unrelated model/provider settings and servers.

OpenCode V2 places connections under `mcp.servers` and uses `disabled: true` to keep a connection configured but inactive. Some upstream bridge examples still show V1's direct `mcp.<name>` entries and `enabled` field; use the [current OpenCode contract](https://opencode.ai/docs/mcp-servers/), not those older examples.

## Blender

Launch from the existing menu entry or run:

```bash
BLENDER
```

The menu must use `/studio/bin/BLENDER`. The wrapper runs the helper inside the actual Blender process and forwards the original arguments. Directly launching the native binary bypasses this session preparation.

The helper asks Blender for its native user addon directory and installs a complete `blender_mcp.py` only when that file is missing. It preserves existing customizations. A conflicting addon protocol produces a diagnostic without replacing the file; review the local addon before updating it from the shared release.

Activation uses `addon_utils.enable(default_set=False, persistent=True)`: the addon survives opening another `.blend` during that session, while the helper does not save or rewrite preferences. Preparation failure leaves ordinary Blender available. A `--background` invocation remains a background invocation; upstream does not automatically start its interactive listener there.

The GUI addon listens on loopback port `9876`. Start with scene inspection, then create one test object, read it back, and save a disposable scene under `/studio/projects/mcp-acceptance`. The bridge can execute Blender Python, including changes to scenes and exports; the result remains subject to normal Blender APIs and model accuracy.

Telemetry is disabled in the MCP process. The wrapper suppresses addon update checks so package and addon versions stay paired. Optional external asset and generation services are not part of the local control installation.

Version 2.4.0 still asks for telemetry consent when collection is disabled. The helper seeds its native `blender-mcp/consent_prompt.json` opt-out record under the user's XDG config directory only when missing, so unattended OpenCode runs can finish. Every existing choice or state file is preserved. Run Blender and its MCP server as the same user with matching HOME/XDG paths. This uses the pinned package's consent format; recheck that contract when updating the package.

## ComfyUI

Launch the selected shared installation through Desktop and wait until its backend is ready:

```bash
COMFY
```

The connection helper reads this user's Desktop startup selection and installation registry. It then matches Desktop's port-lock metadata to the live backend process, its owner, the selected `ComfyUI/main.py`, and the listening port. It connects over `127.0.0.1` using the discovered port; it does not assume `8188` or attach to whichever ComfyUI happens to answer first.

Each backend-dependent CLI call resolves the selection again. A stopped, mismatched or ambiguous backend returns an error. A successful MCP handshake alone is possible before the backend starts. SDK 2 can hide the detailed exception from the model; inspect OpenCode's MCP process logs for the actionable Desktop/backend diagnostic. A cold Desktop launch can take longer than MCP initialization: wait for the selected backend to become ready, then retry `server_info`. Use `COMFY` to own application startup rather than asking the MCP helper to create another backend.

The MCP package and its CLI live in their own environment and point at the existing workspace. Keep using the existing shared models, inputs, outputs and workflows. The installation does not reinstall ComfyUI, add custom nodes, or change the selected Desktop instance.

For a first check, call `server_info`, inspect the live nodes/models and submit an API-format export of a small workflow that already runs successfully through Desktop. Confirm the returned job, completion state and actual output file. Available node types and model filenames come from that installation; an MCP connection does not make missing models or custom nodes available. Local control needs no Comfy Cloud account or extra ComfyUI custom node solely for MCP.

Desktop selection remains managed by the [ComfyUI guide](comfyui.md). After changing the selection, ensure exactly one matching backend is ready before issuing new commands.

## TRELLIS Studio

After [installing TRELLIS Studio and UniRig](trellis-studio.md), use the following command to register just this bridge with OpenCode. It uses the usual OpenCode wrapper and config backups and skips Blender, ComfyUI and Unity setup.

```bash
bash scripts/mcp/install.sh --trellis-only
TRELLIS
OPENCODE mcp list
```

The shared registration starts a local stdio process on each workstation. The workstation where you run OpenCode needs its own TRELLIS runtime. Call `studio_status` and `list_profiles` to check the local application. Verify generation and rigging separately by inspecting a completed model and its exported skeleton. See the [upstream MCP workflow](https://github.com/yoslo59/TRELLIS-Studio/blob/a77d36153206d176a4540a1746c7c87e1a93d11e/docs/MCP.md#tool-workflow).

## Unity

The Editor-side Pipeline package is installed per project. Sharing the Unity Editor executable does not add that package to every project. Run the installer with `--unity-project` for each project you want to control, and keep the resulting native manifest changes with its source.

Open the prepared project through `UNITY` or Hub and wait for package import/compilation to finish. Start OpenCode from that same project:

```bash
cd "/studio/projects/unity/MyProject"
OPENCODE mcp list
OPENCODE
```

The project connection runs `unity mcp --tool-groups --project-path PROJECT` through the shared CLI, binding it to the resolved project path. The CLI discovers the Pipeline server in the running Editor; useful Editor tools depend on that connection being ready. The helper preserves and reports an existing Pipeline pin other than `1.0.1` instead of changing it silently.

For an initial check, inspect the selected project's scene, create one clearly named test GameObject, inspect it again, then delete it or keep the change in a disposable test scene. Verify the Editor/project identity before mutation when multiple projects are open.

The native CLI remains available for operations it supports beyond MCP. This integration does not add a second community Unity bridge or replace Hub, project registration, the local Library cache, or existing Android development setup.

## Choose an Ollama model

Use the actual installed model name:

```bash
OLLAMA list
OPENCODE models
```

Select that model in OpenCode. A Modelfile path is not necessarily its installed model tag. The existing custom Qwen context configuration can remain; the MCP installer does not change the model or context size.

[Ollama's OpenCode guidance](https://docs.ollama.com/integrations/opencode) calls for at least 64K context. Context capacity, reliable [tool calling](https://docs.ollama.com/capabilities/tool-calling), and image input are separate capabilities: returning a viewport screenshot from MCP does not prove the configured model can interpret it.

Ollama, ComfyUI inference and Blender GPU rendering share the workstation's GPU. Check available memory before a heavy workflow and avoid assuming all three workloads fit concurrently. Keep tasks small for acceptance; increasing model context also increases memory demand. ComfyUI's memory cleanup cannot release an Ollama model owned by another process.

## Acceptance and troubleshooting

Live acceptance on the existing GPU workstation is recorded in [PR #185](https://github.com/vision-kwest/studio-workstation/pull/185) and the [dated acceptance record](../creative-mcp-acceptance.md). The shared installation, Blender control, ComfyUI execution, Unity scene authoring/save/reopen and OpenCode/Ollama-driven Blender and Unity calls passed on **2026-12-01 UTC**. The user activated Unity through Hub and opened the prepared project for the successful Unity follow-up.

The initial Blender/Comfy checks ran as the ordinary workstation user using an authenticated Xvfb display while DCV was at its logged-out greeter. Fresh HOME/XDG checks reused that same host and its shared applications. The Unity follow-up used the user's existing desktop Editor after the user confirmed login. Same-instance stop/start recovery and retained-artifact integrity were checked; newly provisioned EC2 acceptance and automated DCV login were not tested.

Offline coverage includes **23 focused MCP tests and 24 environment checks**, with CI recorded in the PR. Staged first-install and repeat-install checks using native OpenCode **2.3.2** preserved JSONC comments, model settings, permissions and an existing MCP entry. The active environment's file hashes and modification times were unchanged on repeat installation, and a conflicting dependency lock was refused. A nested shared OpenCode configuration is preserved and refused before creating a competing root configuration. Actual staged Comfy packages also initialized and advertised 41 tools without a Desktop backend, using both current and legacy protocol negotiation.

| Check | Observable result | Status |
|---|---|---|
| Shared installation | Pinned packages install on the existing workstation and register with OpenCode | Live accepted on the existing workstation |
| OpenCode → Ollama → Blender MCP | OpenCode 2.3.2's default agent uses `ollama/qwen3.5-9b-code:latest` to invoke the real Blender MCP and completes with exit 0 | Live accepted after the native telemetry-consent opt-out fix |
| Blender control | Create a cube, save the scene, and read the object back through MCP | Live accepted |
| Blender restart and fresh profile | Launch `BLENDER` with empty HOME/XDG directories, enable the addon and reopen the saved scene | Live accepted on the same host |
| ComfyUI identity | Desktop 1.1.10's selected existing `StudioComfyUI` backend matches its process and native port lock | Live accepted on port 8188; nondefault-port selection is covered by offline listener tests |
| ComfyUI execution and outputs | Submit, wait for completion and retrieve verified 512×512 PNG output from both a core-node graph and an existing SD 1.5 workflow | Live accepted; reused the existing checkpoint without downloading models |
| ComfyUI fresh profile | Discover and restart the shared workspace with empty HOME/XDG directories, then run a workflow | Live accepted on the same host; another 512×512 PNG was retrieved and verified |
| Unity setup and protocol | Import Pipeline 1.0.1, register the resolved project and connect CLI 1.0.0 to Editor 6000.3.29f1 | Live accepted after normal user license activation; 42 Editor tools exposed |
| Unity Editor authoring | Create a cube, change its transform, save/reopen its scene and independently read the transform | Live accepted at `[1.25, 2.5, -3.75]`, 24 vertices/12 triangles; original camera/light scene restored active and clean |
| OpenCode → Ollama → Unity MCP | Existing local Qwen calls live Editor status and scene hierarchy, then reports their results | Live accepted with a test-only read-only agent and native command filter; correct final response and exit 0 |
| OpenCode fresh profile | Link the shared configuration and connect both servers from an empty HOME/XDG profile | Live accepted on the same host; used a separate native service port for the simultaneous test profile |
| Same-instance stop/start | Verify root recovery and retained shared artifacts after the earlier forced stop | Live accepted: journal recovery completed, zero ext4 error counters, local write/fsync/read passed, 13 prior evidence hashes and three PNG hashes matched; no full offline filesystem audit |
| Existing desktop session | Use the Editor opened by the user after Hub sign-in | Live Unity MCP operations passed; login was user-confirmed |
| New workstation | Reuse shared packages/projects on a newly provisioned EC2 host | Not tested; fresh HOME/XDG preparation was checked on the existing workstation |
| Backend not ready | MCP discovery succeeds while ComfyUI starts; backend requests fail until its matching listener is ready | Live observed, then recovered after cold startup; stale, wrong-process and ambiguous locks are also covered offline |

The core-node workload reused the pinned CLI's `EmptyImage → ImageInvert → SaveImage` graph. Its output SHA-256 was `8ddad0529287550d5eeb00af2b059a4eb5c7bfb93353f54458df42bcf9466dbf`. The existing `studio-comfyui-test` SD 1.5 workflow was converted to API format and produced SHA-256 `04952dcd31767c5f2a6f81a8c273d4019e4e05b81a9dd8867077a5b5dac2abc2`. These prove ComfyUI control and output retrieval through MCP; the complete model-driven OpenCode responses above exercised Blender and Unity.

Separate fresh-profile checks used native test agents restricted to one read-only operation and made successful model-driven MCP calls to both apps. Blender produced a correct final summary. Comfy returned correct backend data but that short agent run ended without a prose summary; an unrestricted fresh-profile model attempt also exceeded its 150-second test limit. The [acceptance record](../creative-mcp-acceptance.md) preserves these model-level limits separately from the verified connections and application operations.

| Symptom | Next check |
|---|---|
| Server absent from OpenCode | Restart OpenCode; inspect the active global/project config and V2 schema. On 2.3.2, repeat the first listing against the same service and directory after its plugins initialize |
| Blender tools cannot connect | Launch `BLENDER`; inspect its stderr and the MCP sidebar; check for another listener on `9876` |
| Blender reports incompatible addon | Preserve/review the existing local addon before selecting the matching bundled release |
| Comfy tool reports a generic execution error | Read the MCP process log, open `COMFY`, and wait for exactly one backend matching the startup selection |
| Unity connects without Editor tools | Check normal Hub sign-in and license activation, open the prepared project, then resolve package import or compilation errors |
| Tool connection works but task fails | Separate model/tool-call errors from missing app assets, workflow errors and GPU memory exhaustion |

## Disable or roll back

Use OpenCode's `/mcps` to disconnect a server for the current session. For persistent disablement, set `disabled: true` on its existing V2 server entry. This preserves its command and settings for later reuse.

The installer saves existing config/helper/wrapper files, including `OPENCODE` and `BLENDER`, beside their originals as `.before-studio-mcp.<UTC-timestamp>` copies. Unity setup prints unique `.before-studio-mcp-*` backup paths for an existing project OpenCode config and, before adding Pipeline, `Packages/manifest.json` and any existing `Packages/packages-lock.json`. These are content backups; retain an original symlink when restoring its target's contents.

Close affected apps and OpenCode before selecting a previous shared MCP release. Restore the corresponding helper/configuration backup when reverting an installation; retain project data, model files and existing app preferences. Review any later configuration edits before restoring an entire backup. For a newly created config without a backup, remove only the added MCP entry.

Blender's helper never saves addon enablement in preferences: restoring the previous plain wrapper removes its automatic session activation. The local addon file can remain. For Unity, revert only the Pipeline package changes made by setup, using the saved manifest/lock backups or project history while its Editor is closed. ComfyUI's app and model environment are separate from the removable MCP environment.

## Source contracts

- Blender bridge: [`mcp-for-blender` 2.4.0](https://pypi.org/project/mcp-for-blender/2.4.0/), upstream commit [`3b8cb5d047408a1cc0d5430deea6d2d85ec67073`](https://github.com/ahujasid/mcp-for-blender/tree/3b8cb5d047408a1cc0d5430deea6d2d85ec67073); use its bundled addon rather than fetching a separate moving branch.
- Blender session activation: [`addon_utils.py`, Blender v4.5.0](https://github.com/blender/blender/blob/v4.5.0/scripts/modules/addon_utils.py). Native user paths are obtained from `bpy.utils.user_resource`.
- Comfy bridge: [v0.11.0, `df37dc8963aabd7a2f66fd401a23cee8190cd4e0`](https://github.com/Comfy-Org/comfy-mcp/tree/df37dc8963aabd7a2f66fd401a23cee8190cd4e0); CLI [v1.29.0, `c1abf5aff3eafadd9c04473b3052d5d150b5dc9d`](https://github.com/Comfy-Org/comfy-cli/tree/c1abf5aff3eafadd9c04473b3052d5d150b5dc9d). See [official local MCP documentation](https://docs.comfy.org/agent-tools/mcp).
- Comfy Desktop selection/runtime metadata: [v1.1.10, `ccccb94ff41348f02e96a01eaa1a8895ffc2bf19`](https://github.com/Comfy-Org/Comfy-Desktop/tree/ccccb94ff41348f02e96a01eaa1a8895ffc2bf19), with the existing [Desktop configuration contract](comfyui.md).
- Unity: existing [CLI 1.0.0 installation and checksum](unity.md); official registry artifact [`com.unity.pipeline-1.0.1.tgz`](https://download.packages.unity.com/com.unity.pipeline/-/com.unity.pipeline-1.0.1.tgz), [Pipeline documentation](https://docs.unity.com/en-us/unity-cli/unity-pipeline/unity-pipeline-package), and [supported native MCP replacement](https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli). Recheck newer documentation against the installed CLI version before adopting additional flags.
- OpenCode: [MCP connections](https://opencode.ai/docs/mcp-servers/), including V2 configuration, stdio commands and `/mcps` management.

DaVinci Resolve MCP is outside this initial integration. Its scripting/license requirements and live application control need a separate implementation and acceptance decision.

[Installation index](README.md) · [OpenCode](opencode.md) · [Ollama](ollama.md)
