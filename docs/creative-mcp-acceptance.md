# Creative MCP acceptance — issue #184

Evidence collected on **2026-12-01 UTC** for [PR #185](https://github.com/vision-kwest/studio-workstation/pull/185), based on main `e4d2403aa720432b61243021247ce5c35c8dc565`. See the [operator guide](installation/mcp.md) for installation and rollback.

**Blender, ComfyUI and Unity Editor control passed on the existing GPU workstation.** The user activated Unity and opened the prepared project for the follow-up, which completed scene creation, save, reopen and independent transform readback. Post-stop/start operational recovery and retained-artifact integrity checks also passed. Replacement EC2 provisioning remains untested; the earlier fresh HOME/XDG checks used the same host.

## Scope and actual runtime

The bounded live run used the existing `art2` instance `i-00f6a914fa1c325c0` in `us-east-1`, a `g4dn.2xlarge` with a Tesla T4. Only one workstation ran. Commands executed as the ordinary `workstation` user. `/studio` resolved to the existing writable NFS4 shared mount at `/opt/studio/packages/shared`.

During the initial run, the desktop was at its logged-out greeter and GUI applications ran on a temporary authenticated Xvfb display. Those checks exercised real Blender, Comfy Desktop, GPU inference and their MCP connections. The native `xvfb` test dependency was installed on this host. In the follow-up, the user reported signing into Unity Hub and opening `McpAcceptance184`; live MCP operations used that existing Editor process and desktop environment. The login was user-confirmed, not an automated DCV-login test. Base provisioning, DCV, IAM and security groups were unchanged.

| Component | Observed version or identity |
|---|---|
| Blender | 4.5.16 LTS |
| Blender bridge | `mcp-for-blender` 2.4.0; MCP SDK 1.30.0; addon protocol 17 |
| Comfy Desktop | 1.1.10 |
| Selected Comfy installation | `inst-1795301807902`, `StudioComfyUI` |
| Comfy backend | Existing `StudioComfyUI/ComfyUI`, v0.46.2; actual listener `127.0.0.1:8188` |
| Comfy bridge | `comfy-mcp` 0.11.0; `comfy-cli` 1.29.0; MCP SDK 2.3.0 |
| OpenCode | 2.3.2 |
| Ollama model | Existing `ollama/qwen3.5-9b-code:latest`, local digest prefix `c487920b211c` |
| Unity | Existing CLI 1.0.0; Editor 6000.3.29f1; Pipeline dependency 1.0.1 |

The application versions, models and project assets were reused. No model download, Comfy custom-node installation, or paid Comfy Cloud workflow was needed.

## Source and offline verification

Production code at `68b3e7e1cb6a1db25510c0435f21f7e6491ac682` contains the final configuration preflight guard. The original live installation used `9f7aa9df73b9354b943d25297c8e94f1a4f94f11`; the native Blender consent fix was then deployed from `bb6a2ddb9c854547df44df589dec5f4c5c8586dc`. Exact upstream source contracts and package pins are linked from the operator guide.

- **23 MCP behavior tests passed:** 9 Blender, 5 Comfy, 5 installer and 4 Unity.
- **24 existing environment tests passed.**
- Bash syntax and `git diff --check` passed.
- Actual pinned package installation and `pip check` passed in separate Blender/Comfy environments.
- Native OpenCode first/repeat installation preserved JSONC comments, model settings, permissions and an existing server. Repetition preserved active executable hashes and modification times. A conflicting active dependency lock was refused.
- The nested shared-config regression verifies refusal before config seeding, backups, native calls or wrapper/package deployment, preserving existing bytes and timestamps.
- Actual Comfy MCP initialized and listed 41 tools with both current and legacy protocol negotiation without a Desktop backend. Backend calls correctly require a matching running application.

[CI passed for the final production commit](https://github.com/vision-kwest/studio-workstation/actions/runs/46616049290/job/142533299235). Offline listener tests cover nondefault ports, stale locks, wrong-process identity and ambiguity; the live backend used port 8188.

## Shared installation and configuration preservation

The real installer completed on shared storage in SSM command `f6476fab-0d6b-4132-81f9-ce2f82e2a5dc`. Blender and Comfy packages use separate versioned virtual environments. Native OpenCode registration populated the shared defaults and the existing local profile.

The final production commit was fetched and rerun on the same workstation in command `2587b56d-d07e-4fb6-9401-a9f792559e9a`. The installer returned 0, and the before/after hashes and modification times of both active MCP executables were identical. The source archive SHA-256 was `f55c88f7af6c90b1db41bbcbb9ea0f3ad4d086a4266cd307edac9b5d26a5f5cc`; `scripts/mcp/install.sh` was `b6505a1f0967169d2d1907141a3734fe3dba40204b287ae24ce391136c5e3a79`. A subsequent model request in that same SSM command exceeded its separate test timeout, so the command's overall failure must not be confused with the successful installer result.

This workstation initially had both a local JSON symlink to shared defaults and a private JSONC file. The installer correctly refused that ambiguity. The acceptance operator preserved both originals, then consolidated the base scalar defaults under the existing private settings before rerunning installation. The private model/tool values were retained; their contents are not published here.

Original copies remain beside the local configuration with suffix `before-mcp-reconcile-20261201T082507`. Installer backups use unique `before-studio-mcp` timestamps. The integration does not reset application preferences or edit ComfyUI's Python/model environment.

## Blender: real create, save and reopen

SSM command `647f6675-5abf-4b50-bc12-5ad1a54fdfca` initialized the real MCP server, verified addon protocol 17 and created a UUID-named test scene/object. A separate MCP read confirmed the cube's geometry and saved file contents.

| Observation | Result |
|---|---|
| Scene | `MCP_Acceptance_39a3dae2894d4cb38af8f93c00e5b8d8` |
| Object | `MCP_Acceptance_Cube_39a3dae2894d4cb38af8f93c00e5b8d8` |
| Location | `[1.25, -2.5, 0.75]` |
| Geometry | 8 vertices, 12 edges, 6 faces |
| Saved file | `/studio/projects/mcp-acceptance/issue184/blender-39a3dae2894d4cb38af8f93c00e5b8d8/acceptance.blend` |
| File size | 493,476 bytes |

The test saved a copy to its own acceptance directory. Later, `BLENDER` was restarted with an empty HOME and XDG directories and opened that saved scene. Another real MCP read confirmed the file path, cube and protocol, without resetting or saving native preferences.

### Live-discovered Blender consent fix

The upstream bridge still requests telemetry elicitation when `DISABLE_TELEMETRY=true` but native consent-prompt state is absent. In the first model run, application calls succeeded but the unanswered elicitation made OpenCode exit 1.

The session helper now seeds the upstream `blender-mcp/consent_prompt.json` with a version-2 decline only when the path is missing. It preserves existing consent state, including malformed/unknown-version files and symlinks. The deployed helper SHA-256 is `c0bdbcdcb22f63871e7535a931ec092a3e2f30404c74bde1990e6c55a184535d`. Subsequent model execution completed with exit 0 and telemetry disabled.

## ComfyUI: real workflow submission and output verification

Each client used the installed MCP process, inspected the selected running backend, validated an API-format graph, submitted it, waited for completion and fetched the output. Actual PNG bytes, dimensions and hashes were checked. All output paths below are under `/studio/projects/mcp-acceptance/issue184`.

| Workflow | Prompt ID | Retrieved file | Result |
|---|---|---|---|
| Pinned CLI core graph: `EmptyImage → ImageInvert → SaveImage` | `4b445908-9a2f-45c0-8566-37381e43083c` | `comfy-smoke-1/outputs/4b445908_000.png` | 512×512; 2,310 bytes |
| Existing `studio-comfyui-test` SD 1.5 graph | `68467ecc-cb3d-46c5-9e0c-04c875c70225` | `comfy-sd15-1/outputs/68467ecc_000.png` | 512×512; 476,554 bytes |
| Core graph after fresh-profile application restart | `cbdd0317-f91e-400f-89ce-e508cf819728` | `comfy-fresh-1/outputs/cbdd0317_000.png` | 512×512; 2,310 bytes |

SHA-256, in the same order:

```text
8ddad0529287550d5eeb00af2b059a4eb5c7bfb93353f54458df42bcf9466dbf
04952dcd31767c5f2a6f81a8c273d4019e4e05b81a9dd8867077a5b5dac2abc2
ca4ba0a111deadd85af9eb1622eca9503df046750d668f6939f4eb5b22d74717
```

The existing UI graph at `/studio/projects/comfyui/workflows/studio-comfyui-test.json` was converted to API format with its node parameters preserved and only a unique output prefix substituted. It reused `v1-5-pruned-emaonly-fp16.safetensors`, 20 steps and seed 12345. The original workflow and checkpoint were not modified.

Commands: `2f3ec1a3-0400-4e7a-974d-b88ee52fee7c` (core), `b2babe39-e330-46b6-a902-ea307dfb56dc` (SD 1.5), and `18070aa8-d5fb-4f75-b6dc-f56d30c7d9f7` (fresh profile).

An early request during Desktop cold startup failed because no matching listener existed yet. Retrying after the native backend became ready succeeded without changing the adapter. The helper did not start an extra backend or attach to an arbitrary endpoint.

## OpenCode and Ollama

The default OpenCode agent using the existing local Qwen model made actual `studio-blender.get_scene_info` and `studio-blender.execute_blender_code` calls, used the returned scene/geometry values, and completed with exit 0. SSM command `2da6fb74-9510-4d5a-9f3e-e0fd2ee4fb36` ran from 09:04:22 to 09:05:11 UTC. The accepted run had no shell tool calls or error events. A separate restricted native-agent check also passed; that test agent is not part of the deployed shared configuration.

The scripted harness supplies `stdin=subprocess.DEVNULL`: OpenCode otherwise reads the remaining heredoc script as part of its prompt. One earlier attempt exposed that harness error and was canceled; it is not counted as a model-capability result.

### Empty HOME/XDG on the same host

The fresh profile at `/tmp/studio-mcp-184/fresh-home` started with empty local state and reused the same shared executables and projects. The normal wrappers prepared Blender's addon/decline record and Comfy Desktop's installation metadata. Blender reopened its saved scene and Comfy generated the third verified output above.

`OPENCODE` linked its missing local config to the shared OpenCode file. Because the original user's managed service was still running on port 49374, the simultaneous test profile used the native `opencode service set port` setting with a free loopback port, 32791. This was isolated test-profile state, not a shared service-port change.

The first native MCP listing returned an empty catalog while plugins initialized. Repeating against the same service and directory showed both `studio-blender` and `studio-comfy` connected; `OPENCODE models` also listed the existing Ollama models. SSM command `5c4b53f2-4ea8-4cb4-8caf-da34888bb4ee` records those successful results. OpenCode 2.3.2's [MCP handler](https://github.com/anomalyco/opencode/blob/c0ad18b402eb2827fc1ee71c171b1177b3fc02d1/packages/server/src/handlers/mcp.ts) reads the current server catalog without waiting for the separate plugin-activation gate. No production workaround was added.

One default-agent request from the fresh profile exceeded the 150-second test limit after emitting only a step-start event. No tool result was observed, so that attempt is not accepted as fresh-profile model execution. Ollama reported the model loaded with 131,072 context and the GPU was busy; those observations do not establish the cause of the delay. The earlier default-agent run from the established local profile passed as recorded above.

A subsequent fresh-profile run used test-only native agents restricted to one read-only MCP operation each. Both processes exited 0 and made completed real tool calls: `studio-comfy_server_info` returned the selected `StudioComfyUI` path and `http://127.0.0.1:8188`; `studio-blender_get_scene_info` returned the saved scene, cube coordinates and six faces. Blender's final answer correctly reported the scene, object count and coordinates. The three-step Comfy agent first tried an unavailable `server_info` skill, recovered by calling the MCP tool, then ended without a final prose answer. Its **tool invocation** passed; a complete narrated response is not claimed. Command `771c4936-6902-414e-b46f-bb6c0ecb9b0e` and `evidence/fresh-model-proof.json` record this distinction. The test agents do not alter shared or existing user agent permissions.

These initial checks establish local-profile preparation and application restart on one host. The later stop/start and user-prepared desktop checks are recorded below; replacement-host provisioning remains untested.

## Unity: initial license blocker

Native `unity license status --format json` returned `active: false`, `LICENSE_NOT_ACTIVE`, exit 4. Native bare project creation could not finish without a license. No activation, purchase, terms acceptance or Unity Cloud resource creation was attempted.

The disposable `/studio/projects/unity/McpAcceptance184` directory was completed as a minimal Unity 6 scaffold after that failed creation attempt. The native setup helper added the Pipeline 1.0.1 dependency to its package manifest and registered the resolved project path with OpenCode. Its native MCP server initialized, but only `unity-cli-status` was available without a connected Editor. This proves configuration and protocol startup; it does not prove package import, compilation or authoring.

The failed creation's stale test `Temp/UnityLockfile` was preserved by moving that test directory to `Temp.before-mcp-create-20261201T085419` after verifying no Editor was running. Existing studio projects were not changed by project setup.

The initial run left Editor authoring pending. The user subsequently completed normal Hub sign-in and activation and opened this project, enabling the follow-up below.

## Unity: live authoring follow-up on 2026-12-01

The existing user-launched Editor reported version **6000.3.29f1**, the expected canonical project `/opt/studio/packages/shared/projects/unity/McpAcceptance184`, status `ready`, no compilation/domain reload, and stopped Play mode. The native license check reported active/signed-in. Pipeline **1.0.1** was imported and operational; CLI **1.0.0** exposed **42** real Editor tools. No package, Editor or model upgrade was required.

The initial untitled scene contained only `Main Camera` and `Directional Light` and was clean. Native additive scene creation required it to have a saved path, so it was preserved as `Assets/McpAcceptance184/BeforeAcceptance_a23fdc3d7da04db7b6afe9de25146ee0.unity`. A separate empty acceptance scene was then created. All scene operations below ran through the native MCP connection as `workstation`.

| Observation | Result |
|---|---|
| Saved scene | `Assets/McpAcceptance184/Acceptance_a23fdc3d7da04db7b6afe9de25146ee0.unity` |
| GameObject | `MCP_Acceptance_Cube_a23fdc3d7da04db7b6afe9de25146ee0` |
| Transform after reopening | `[1.25, 2.5, -3.75]` |
| Native cube mesh | 24 vertices, 12 triangles |
| Saved file | 6,660 bytes; SHA-256 `77f37554b110a9fe4993423fce9e0b0bb4fe6f44f9e1adbe9ce0e4185b69dd6f` |
| Original scene | Restored as active, clean, with its two original roots |
| Reopened acceptance scene | Loaded, clean, with one cube; independent `component.get_fields` confirmed `Transform.m_LocalPosition` |

Native `gameobject.create` made the cube, a guarded MCP `script_eval` set its transform, and `scene.save` wrote the scene. Another guarded `script_eval` closed and reopened only the test scene, verified its mesh/transform, and restored the original active scene. Subsequent native hierarchy and component reads verified the reopened object independently. Authoring completed in SSM command `ace5aeb5-5529-4902-b2d2-021d52ad0699`; independent field readback completed in `dfac0646-cf5b-45ef-8bf0-486b34e67e7b`.

The pinned native `scene.set_active` command returned an error when asked to activate a scene that `scene.list_open` already reported active. The test continued from the verified active state and restored the original scene through the Editor API. This observed redundant-call behavior required no integration change.

Filtered results, the exact reviewed calls, catalogs and `unity-authoring-proof.json` are retained under `/studio/projects/mcp-acceptance/issue184/evidence/unity-followup-4tuthmlc`. The original project, camera/light scene and acceptance scene remain saved on shared storage.

### OpenCode/Ollama reads the live Unity scene

SSM command `a99a048a-ce93-4de6-844b-91edd9706fa9` ran OpenCode **2.3.2** with the existing `ollama/qwen3.5-9b-code:latest` model from **20:27:30 to 20:29:00 UTC**, exiting **0**. The model made completed `studio-unity_editor` (`status`) and `studio-unity_scene` (`get_hierarchy`) calls. It then correctly reported the Editor version, canonical project path, acceptance scene, exact cube name, and `Transform`, `MeshFilter`, `BoxCollider`, `MeshRenderer` components. No model error event or additional tool call occurred.

This bounded read-only check used a test-only four-step native agent and a standalone OpenCode process. Its configuration was supplied to that child process through `OPENCODE_CONFIG_CONTENT`; shared/user agent permissions were unchanged. The native Unity command was derived from the installed project registration and filtered to `editor.status,scene.get_hierarchy`. Live catalog inspection confirmed that only those two commands remained. The filter and agent are test controls, not changes to the normal full Unity registration. Initial immediate listings in a new background-service directory had returned an empty catalog; the explicit standalone configuration removed that test-context ambiguity.

`unity-model-proof.json` retains the actual calls, returned data and final answer; `model-result.jsonl` preserves the native events. The existing project's normal OpenCode listing independently showed `studio-unity` connected.

Final SSM command `62b8666f-8aa9-41a5-a8be-df2e0c64534e` confirmed both scenes remained loaded and clean, the original was still active, and the saved acceptance-scene hash was unchanged after model inspection. The follow-up manifest records **21** evidence files; its SHA-256 is `c9e84aa896f08c1c95c6a5c37df71f5bc6f4b792e90dc547bcd76bfb9a3bf7f0`. Desktop session environment and private licensing/configuration data are excluded from that manifest.

## Safety, retained data and rollback

Before starting art2, an independent Scheduler stop guard targeted only that instance, with deadline `2026-12-01T10:13:52 UTC`. Its existing native expiration/readiness automation remained in place. Normal `StopInstances` was requested at `2026-12-01T09:41:54.888894+00:00`, after saving the evidence and stopping the temporary OpenCode service. The console reached the power-off target but stalled on the same test Blender, Comfy and OpenCode processes. At `09:51:00 UTC`, `StopInstances(Force=True)` was requested for this instance using AWS's [documented stop recovery](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/TroubleshootingInstancesStopping.html). EC2 confirmed **stopped at `09:52:52 UTC`**, and the instance-specific temporary Scheduler guard was then deleted. No skip-OS-shutdown option, termination or volume deletion was requested.

The user restarted art2 for the follow-up. Before further authoring, SSM command `508c367b-cf96-408f-b0a4-1abfa57df1a0` verified that the root ext4 journal recovery completed during the new boot, the root and shared mounts were writable, and the kernel's ext4 error count and first/last error timestamps were all zero. The current-boot log scan found no ext4/JBD2/I/O errors. A local temporary-file write, `fsync` and readback passed. All **13** prior evidence-file hashes and all **three** retrieved PNG hashes matched their pre-stop records. `restart-health.json` retains the filtered results.

These checks establish operational recovery and integrity of the checked artifacts after the same instance's stop/start. **No full offline filesystem audit was performed**, and no filesystem checker was run against the mounted root. Replacement-host provisioning remains outside the live evidence.

The follow-up leaves the user's workstation and Unity Editor running. Its normal native expiration schedule remains enabled for `2026-12-01T21:09:15 UTC`; the initial test's temporary guard was not recreated or substituted for that schedule.

Acceptance artifacts live below `/studio/projects/mcp-acceptance/issue184`; the Unity project is separate at `/studio/projects/unity/McpAcceptance184`. The `evidence` subdirectory contains filtered JSON results, hashes, the final-install proof and repeatable MCP clients. The initial run's manifest records 13 evidence files at `2026-12-01T09:41:06.578842+00:00`; the follow-up has its own 21-file manifest as recorded above. Raw private OpenCode configuration and Unity licensing logs are excluded.

Shared application payloads, models, project data and original configuration backups are retained. Stopping compute retains EBS/EFS storage and their normal storage charges. No destroy or storage deletion is part of this task.

Rollback uses the existing timestamped helper/wrapper/config backups and previous MCP version links, as described in the operator guide. Undo only the new native project package/configuration changes if reverting Unity setup.
