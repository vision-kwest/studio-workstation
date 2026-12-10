# RES 2026.06 Deviation Register

> **Historical register with continuing relevance:** The numbered RES deviation reviews here preserve their original design and review chronology. Some early items described proposed changes that were subsequently implemented and validated. For the accepted live runtime and current operator commands, refer to [runtime provenance](../runtime/README.md) and [Studio CLI](studio-cli.md); do not use old approval notes as current deployment gates.

**Status: design choices recorded, including approved Option A manual SSM credential enrollment. No approved standalone code patch set yet.**

Every change from the pinned upstream RES commit must be recorded here *before* implementation. Do not treat a proposed removal as proven safe.

| ID | Upstream path / behavior | Proposed change | Necessity | Evidence required | Status |
|---|---|---|---|---|---|
| D-001 | RES Cognito/AD/SSSD and DCV external auth | Replace with Linux account + DCV `authentication=system` | No RES directory or broker for one machine | Trace auth config generation, PAM behavior, session permissions and successful DCV login | **Proposed** |
| D-002 | RES connection gateway, broker, ALB and session URLs | Direct restricted DCV port 8443 | Eliminate RES management infrastructure | Trace DCV server settings, TLS and session lookup requirements | **Proposed** |
| D-003 | RES EFS/FSx/NFS/S3 mount integration | Encrypted local EBS only | Single-machine storage | Confirm installer and Python bootstrap do not require mounts | **Proposed** |
| D-004 | RES cluster/session agent lifecycle | Retain minimal console startup/readiness behavior; remove RES-only state reporting | No RES control plane | Full Python and systemd dependency graph | **Needs investigation** |
| D-005 | RES CloudFormation/cluster orchestration | One EC2 instance, role, SG and EBS | Reduce cost and complexity | Confirm all bootstrap inputs and instance metadata requirements | **Proposed** |
| D-006 | RES GPU/DCV installation | Preserve upstream code and configuration | Fidelity to working demo | Test NVIDIA T4 and CPU headless variants | **No deviation intended** |
| D-007 | RES runtime reboot/continuation | Preserve original logic; do not invent new systemd state machine | Avoid prior ordering-cycle regression | Trace exact user-data/systemd/cron handoff | **No deviation intended** |

## Gate 3 and Gate 4 review references

- [Gate 3 security review](GATE_3_SECURITY_REVIEW.md): Option A first-login activation is approved as a design; exact historical DCV version, PAM, TLS and runtime authorization remain open.
- [Gate 4 minimal patch specification](GATE_4_MINIMAL_PATCH_SPEC.md): file/function-level proposed adaptations for D-001–D-005; D-006 and D-007 must remain unchanged. Exact unified diffs and explicit implementation approval are still required.

## Entry template

For every additional deviation, document:

- **ID and upstream file/function/line range:**
- **Exact original behavior:**
- **Minimal replacement and patch diff:**
- **Standalone dependency requiring the change:**
- **Alternatives rejected and why:**
- **Evidence and tests:**
- **Security and cost effects:**
- **Reviewer approval and date:**

## Local swap on new desktops (Issue #195)

The owner requested 50 GiB usable swap after a ComfyUI host-memory failure and
provided a successful 32 GiB incident workaround. New CPU/GPU desktops add a
local util-linux preparation helper and native systemd oneshot before the existing
RES installer; GNOME/DCV require that service on subsequent boots. Existing
workstations and the separate publisher workflow are not retrofitted.

Upstream remains RES `2026.06`, commit
`1f526a241fb293a29fb018f08ccf81c100c05a42`: the multipart bootstrap template,
`scripts/virtual-desktop-host/linux/install.sh`, `install_post_reboot.sh` and
`scripts/common/linux/install_common.sh` retain their installation/reboot logic.
There is no swap setup in the inspected upstream path. Swap uses no EFS, extra
AWS resource, IAM grant, package download or change to memory-pressure policy.

The helper prefers property-identified, safely reusable or zero-filled EC2
instance storage; the fallback is an exclusively created root-EBS file with a
free-space reserve. Native `blkid`, `mkswap` and `swapon` verify ownership and
exact usable size, including the header page. Conflicts fail without swapoff or
resizing. cloud-init's once-per-instance swap does not recover erased NVMe;
systemd-repart adds partition configuration without removing these safety checks.
This native comparison is the simplification review for the helper's size.

The renderer gzip/base64-encodes its standalone install command, including exact
helper sources and the unchanged optional-software script, to stay within EC2's
16 KiB user-data limit. The region is passed outside the payload for CloudFormation
substitution; the upstream MIME/bootstrap template remains unchanged. Readiness
checks swap only where the new service is installed. Tests and
the implementation PR distinguish source/offline evidence from actual fresh
desktop, reboot and EC2 stop/start acceptance; the incident workaround alone does
not establish the new implementation's live acceptance.

## Shared Comfy default path (Issue #131)

The shipped Comfy template uses name `StudioComfyUI` and path `/studio/apps/comfyui/main/StudioComfyUI`. Deployment uses the existing `--set-default` selector to capture actual registration or manifest metadata. This is a name/path change; the existing helper behavior and RES 2026.06 remain unchanged.

## Desktop administrator access (Issue #144)

The renderer adds the selected CPU/GPU desktop account to Ubuntu's native `sudo` group after account creation, including an existing-account bootstrap retry. Initial password locking/enrollment and other group memberships are preserved. Ubuntu's password-required sudo policy is reused. RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42` and its standalone bootstrap, driver handling, DCV and reboot continuation remain unchanged; the standalone path already skips directory-service sudoers configuration. Live desktop password authentication remains a separate acceptance check.

## Default desktop SSH access (Issue #70)

The owner approved public IPv4 SSH for all future CPU/GPU desktops. The existing
workstation security group adds TCP/22 from `0.0.0.0/0`; `ClientCidr` remains the
DCV-only selector. Publisher retains its supplied security group and SSM bootstrap.

RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42` calls
[`restrict_ssh.configure(session_owner=True)`](https://github.com/aws/res/blob/1f526a241fb293a29fb018f08ccf81c100c05a42/source/idea/idea-bootstrap/src/ideabootstrap/ssh/restrict_ssh.py)
then [`disable_ssh.configure()`](https://github.com/aws/res/blob/1f526a241fb293a29fb018f08ccf81c100c05a42/source/idea/idea-bootstrap/src/ideabootstrap/ssh/disable_ssh.py).
The latter attempts to disable/stop `sshd` socket/service aliases and catches errors.
Those archive contents remain unchanged. After DCV readiness, the existing
`scripts/setup_workstation_software.sh` applies the approved native sshd settings
and enables Ubuntu's `ssh.service` on each boot before its EFS mount attempt.
This reuses the existing setup service without a new RES archive or service.

The effective policy requires public keys for the UID 2000 desktop account,
disables password, keyboard-interactive and root login, enables TCP forwarding
with `GatewayPorts no`, and retains local authorized-key files alongside
the separate local `.ssh/authorized_keys.studio`. After EFS is ready, setup copies
the public-key source `/studio/config/ssh/authorized_keys` into that local file.
Live inspection found the EFS mount root owned by UID/GID `1000:1000`, mode `2775`,
while its shared subtree is `2000:2000`, mode `2755`. Direct sshd reads through that
mount would violate native `StrictModes`; the local copy preserves shared ownership
and permissions. SSH starts before EFS, and a previously copied key survives an EFS
outage. Copies refresh during setup/reboot when the source is available; revocation
requires refreshing every workstation and removing any duplicate local key.
Only approved public keys are shared; private keys stay on the client.
DCV authentication, GPU initialization and native reboot continuation are preserved.
The implementation PR records offline checks and actual login/forwarding/reboot
acceptance separately; this entry does not claim those tests have passed.

## Larger GPU workstation size (Issue #149)

The existing persistent GPU profile also accepts `g4dn.2xlarge` in the CLI,
CloudFormation parameters and inventory ownership checks, including inventory's
legacy profile inference. `g4dn.xlarge` remains the default; the historical Task 7
temporary renderer and launcher retain their original size restriction. Both
sizes use the same RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42`
GPU-family path, pinned archives, AMI, storage and native stop schedules. No
upstream provisioning code changes. Issue #149 records validation results and
remaining live acceptance.

## A10G and L4 GPU workstations (Issue #190)

The persistent GPU profile accepts `g5.xlarge` and `g6.xlarge` through the CLI,
rendered CloudFormation parameters and inventory. Shared readiness checks verify
T4, A10G or L4 hardware and accelerated OpenGL before the AWS lifetime handoff.
A failed NVIDIA probe propagates even if it prints a recognizable GPU name.
RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42` already dispatches
`g5` and `g6` through `install_nvidia_grid_drivers` in
`source/idea/idea-bootstrap/resources/scripts/dcv/linux/gpu_drivers.sh`.
The existing pinned bootstrap, driver IAM policy and `STUDIO_GPU_FAMILIES`
configuration provide that path. Validation is recorded in Issue #190.

Live G5 acceptance exposed a missing DCV license-bucket permission on the shared
workstation role. CPU/GPU stacks now add the regional `s3:GetObject` grant to their
existing `BootstrapReadPolicy`. This restores the RES host-role licensing contract
from `source/idea/infrastructure/install/policies/virtual_desktop_dcv_host_policy.py`
and its `infra_utils/arn_builder.py` bucket definitions, using the narrower read
documented in [AWS DCV licensing](https://docs.aws.amazon.com/dcv/latest/adminguide/setting-up-license.html).
Publisher rendering and guest installation are unchanged.

## Creation failure diagnostics (Issue #151)

The guarded-create error path reports CloudFormation resource failure reasons and
the observed workload state, including native rollback to `DELETE_COMPLETE` and
the existing explicit orphan-safeguard cleanup command. Best-effort diagnostics
follow the ownership-checked stop attempt and retain the original failure if
event lookup fails. RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42`,
bootstrap, native rollback, stop permissions and cleanup behavior are unchanged.

## Hostname release after timed stops (Issue #156)

A shared EC2 stopped-event handler, with periodic reconciliation, detaches only the
verified stopped owner's exact EIP association. Existing native stop schedules and
IAM scopes remain unchanged; certificate reconciliation stays in the existing CLI
claim path. Manual release accepts the same stopped-owner association already
detached by background cleanup. RES 2026.06 commit
`1f526a241fb293a29fb018f08ccf81c100c05a42`, bootstrap, DCV, EFS and disk lifecycle
remain unchanged. The implementation PR records offline and live acceptance.

## Historical warning

Earlier custom Image Builder and v0.6.0 systemd-bootstrap implementations diverged substantially from RES and encountered repeated build failures, including a custom service ordering cycle. These are *not* approved deviations and should not be reused as the canonical implementation.

The register is a planning artifact. No AWS resource or provisioning script is changed by this documentation PR.

## Issue #100 — restoring RES runtime GPU installation (draft)

Against upstream `aws/res` **2026.06** commit `1f526a241fb293a29fb018f08ccf81c100c05a42`: retain `scripts/dcv/linux/gpu_drivers.sh`, `virtual-desktop-host/linux/install.sh` and `install_post_reboot.sh` stage order. Replace only the Studio CLI’s custom baked GPU AMI selection with the existing verified Canonical 24.04 parent AMI. Retain upstream RES's signed `aws s3 cp --quiet --recursive` command unchanged. The missing role dependency was restored through IAM inline policy `StudioRes202606NvidiaGridRead`: `s3:ListBucket` for the distribution's `latest/` prefix and `s3:GetObject` for the exact 595.91.07 file; unrelated prefixes/objects are denied. One minimal archive adaptation adds SHA-256 verification (`cae8d82b8407c6371805485b148aa667550abf1775ea7999be69da81cf593156`) immediately after the upstream download, returning nonzero on missing/bad content. A standalone NVIDIA post-reboot check requires the driver executable and `nvidia` module for the active kernel before RES writes its ready marker. The 2026-11-15 guest test confirmed signed S3 List/HEAD was denied and unsigned read succeeded; the old archive failed in `gpu_drivers.sh` at 01:35:37 UTC. **Published candidate, not live accepted:** installation script at `releases/issue100-res-native-20261115/res-2026.06/installation-scripts.tar.gz`, VersionId `sgj5wZfqMTRUImWDDbxR08emK755aU7A`, SHA-256 `6d3187049ecee202167cc462492431e3cb9a2a22d78300a8189db3fa2924ee7d` (42,994 bytes), produced reproducibly from pinned RES sources by the existing CloudShell release tool. The old PR #65 installer and application archives remain unchanged.

## Issue #100 follow-up — RES package-selection policy (November 25, 2026)

The owner superseded the proposed GRID version pin with the package-selection
policy of RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42`.
Retain upstream configuration and requirements byte-for-byte, including NVIDIA
`latest/`, the DCV bundle and Python pins. Remove the added driver checksum and
derive DKMS checks/builds from the installed module version; retain early DKMS.
The post-ready State Manager association reuses RES's packaged Debian EFS build
functions instead of a fixed Distributor release. It retains functional checks,
cloud-owned retries and DCV isolation, bypasses the upstream watchdog-only
shortcut and reinstalls the just-built package if the helper remains broken.
Separate Rez selections remain intact.
See [release provenance and deployment gates](../runtime/README.md#res-package-selection-policy--november-25-2026).

## Issue #100 follow-up — creation bootstrap dependencies (November 25, 2026)

RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42`, archive contents
and package selection remain unchanged. A native `AWS::IAM::RolePolicy` belongs
to each desktop stack, and EC2 explicitly depends on it. The existing desktop role
receives reads for the same archive keys/versions selected for user data, plus
RES's upstream NVIDIA source for GPU stacks. CLI preflight verifies the actual
profile-to-role mapping. No custom resource or client-side IAM continuation is
added; deleting a desktop removes only its uniquely named policy.

The initial versioned archive transfer retries up to 13 times with 10-second
delays for IAM propagation and retains checksum/marker ordering. The existing
read-only readiness probe recognizes an explicitly failed initial cloud-init
run, preserving ordinary reboot retries and the AWS stop deadline. This does not
change data ownership, expiration or installer stages. Offline/source validation
does not establish fresh-instance acceptance; no `art6` bootstrap recovery is part
of this correction.

## Issue #100 follow-up — lifetime Automation authorization (November 25, 2026)

The `art7` State Manager dispatch failed before starting Automation: CloudTrail
event `8ff03a2c-989e-4278-9255-5474334ac08b` records denial on the readiness
document ARN. Replace the deprecated `automation-definition` grant with the exact
document ARN and account/region-scoped `automation-execution/*`, as required by
[AWS's current IAM resource guidance](https://docs.aws.amazon.com/systems-manager/latest/userguide/security_iam_service-with-iam.html).
Execution IDs are allocated when started; other runbook documents remain outside
the grant. The existing trust, PassRole, workflow, timers and RES 2026.06 commit
`1f526a241fb293a29fb018f08ccf81c100c05a42` provisioning remain unchanged.
Read-only policy simulation confirms the denial/correction; fresh native dispatch
and lifetime handoff remain live acceptance gates until recorded in the PR.

## Comfy helper argument validation (Issue #142)

The existing Studio Comfy helper now strictly parses its own options before configuration access or app launch. Native AppImage arguments follow an explicit `--` separator. This prevents a mistyped option from starting Desktop and retains normal launch, default selection and update behavior. RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42`, provisioning, Comfy Desktop, shared templates and local-state handling are unchanged.

## Ubuntu desktop update prompts (Issue #137)

The renderer creates a native per-user XDG `Hidden=true` override for
`update-notifier.desktop` and masks Ubuntu Noble's `update-notifier-release.path`
and `.service` for each new CPU/GPU desktop account. The masks affect the GUI
release notification, not manual upgrades or APT security-update policy. These
preferences are local and precede the first GNOME session. RES 2026.06 commit
`1f526a241fb293a29fb018f08ccf81c100c05a42` installers, driver handling and reboot
continuation remain unchanged; this does not resolve later kernel/driver mismatch.

## Studio application shell (Issue #140)

The optional software layer adds `studio env`, a child Bash shell, and small uppercase wrappers for the existing shared application paths. The existing Comfy helper and its registration/default/update behavior are reused unchanged. OpenCode seeds only an individual global configuration link; application databases and service state remain local. OLLAMA resolves the existing Rez package and shared models without starting a server.

The post-DCV setup creates the user-owned shared command/project directories, adds the local `studio` symlink and installs Ubuntu's `ripgrep` alongside the existing menu utilities. These precede optional Rez. RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42` installers, DCV/GPU behavior, reboot continuation and workstation lifecycle remain unchanged. Source verification and offline checks do not establish live desktop acceptance; the implementation PR records that evidence separately.

## Desktop idle defaults (Issue #165)

The owner requested automatic blanking and screen locking disabled on future
CPU/GPU workstations. The renderer installs a native GSettings vendor override
before RES desktop installation: session `idle-delay=uint32 0` and screensaver
`lock-enabled=false`. Package schema triggers compile it on initial installation;
bootstrap reentry also compiles it when desktop schemas are present. User choices
remain editable and take precedence. RES 2026.06 commit
`1f526a241fb293a29fb018f08ccf81c100c05a42` desktop prerequisites, GNOME/DCV order,
reboot continuation and authentication remain unchanged. The upstream
`gnome_utils.configure()` animation workaround applies only to AL2023.
The implementation PR distinguishes native schema checks from fresh-login proof.

## Ollama startup service (Issue #92)

The owner now requests an Ollama server on every normal workstation boot. The optional software setup enables a native systemd service after verifying Rez, running the existing uppercase wrapper as the desktop user with a localhost listener and the shared model store. systemd retries failures without an EFS readiness dependency or a custom startup manager; no model is downloaded or preloaded. The deliberate `--no-studio-software` opt-out also skips this service. RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42`, desktop readiness, GPU setup and shared model/context configuration are unchanged. Real boot and GPU acceptance remain separate from offline validation.

## Autonomous EFS helper provisioning (Issue #86)

The CPU/GPU stack owns a native State Manager association and Command document,
replacing the local CLI command. Its current installer reuses the packaged RES
EFS build functions as described above. It preserves a healthy helper and repairs
interrupted installation before the existing guest service mounts storage.
The dispatch role permits only the exact workstation and this fixed document.
RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42`, driver/DCV stages,
EFS permissions and shared-data handling remain unchanged. Source evidence and
remaining live gates are in [EFS helper provisioning](efs-helper-install.md).

The readiness Automation now invokes that same EFS document before full readiness
and retries through native Automation every 60 seconds, subject to the existing
setup deadline. This removes the demonstrated wait for State Manager's next
30-minute run after RES readiness. A nonblocking native file lock and a second
helper check prevent overlapping Automation/association builds. No RES source,
package selection, guest IAM or additional AWS resource changes. The PR records
offline and fresh-instance acceptance separately.

## NVIDIA kernel updates (Issue #168)

RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42` installs Ubuntu's
`dkms` in DCV USB setup, after the NVIDIA installer has already run. The overlay
installs DKMS and the AWS header metapackage in a separate, checked APT step within
the existing GPU prerequisites, then requests `--dkms` on the full GRID installation.
The first live test showed that the legacy batch can fail because the older AMI's
`linux-modules-extra-7.0.0-1014-aws` package is unavailable, preventing every package
in that transaction from installing. The dedicated step exits on its own failure;
the original RES package selection and diagnostics remain intact.
The standalone GPU post-install check requires the installed
driver's DKMS registration, `AUTOINSTALL="yes"`, and matching NVIDIA modules for
the running and staged newer AWS kernels before RES can mark setup ready.
Native DKMS performs builds; there is no additional driver manager or boot service.
The pinned NVIDIA payload/checksum, module flavor, RES reboot sequence, CPU path,
DCV setup, and APT security-update policy are preserved. Existing workstations
require the separately verified repair; a new CLI release does not retrofit them.
Offline contracts and fresh GPU/kernel-transition acceptance are reported separately
in the implementation PR and [runtime provenance](../runtime/README.md).

## Readiness-based workstation lifetime (Issue #68)

The CPU profile now selects the same 150-minute default as GPU (#186). Both
use the existing desktop readiness handoff and stack-owned stop schedule.
Older untimed CPU stacks require an explicit manual start through the Studio CLI.

The original CLI starts the selected lifetime after CloudFormation completes,
before RES and Studio setup. New timed CPU/GPU stacks retain the native stop
schedule but initially allow 60 minutes for setup. A stack-owned SSM Automation
document, scoped execution/dispatch role and initial association move that same
deadline to readiness plus the selected duration. Start submits the durable
Automation before starting EC2. Existing RES 2026.06 commit
`1f526a241fb293a29fb018f08ccf81c100c05a42`, GPU installation and guest setup service
are reused unchanged; the observer verifies their actual completion and writable
shared-storage access. Native SSM waits, Run Command and bounded loop actions
handle reboots, with generation/deadline guards on the short schedule update.
No Lambda, database, guest Scheduler permissions or replacement installer is added.
Existing stacks retain explicitly labelled legacy timing; no automatic migration
is performed. Source/offline validation and live readiness acceptance are separate.

The readiness role uses the exact schedule ARN assembled from its group and name.
CloudFormation's schedule `GetAtt` omits the custom group during lookup
([AWS issue #1726](https://github.com/aws-cloudformation/cloudformation-coverage-roadmap/issues/1726)),
which caused `art4` creation to roll back. An explicit dependency on
`AutoStopSchedule` preserves creation order before the readiness role and association.
The IAM scope, timer behavior and RES provisioning are unchanged by this correction.

## Complete workstation readiness (Issue #100)

The CLI previously completed after DCV while shared setup could still be pending.
Create, start and check-ready now reuse the existing lifetime readiness checks,
including successful Studio setup, writable EFS, desktop-user access and the menu
link. Both observers also require a readable shared launcher. Fixed check labels
report the pending stage. RES 2026.06 provisioning, native EFS scheduling and
package selection remain unchanged; offline checks and live GUI acceptance are
reported separately.

The CLI observation window uses the existing 60-minute setup allowance; native EFS
first succeeded on art7 after 35m34s, beyond the previous fast retry budget.
The GPU probe follows [RES's active Xorg authority discovery](https://github.com/aws/res/blob/1f526a241fb293a29fb018f08ccf81c100c05a42/source/idea/idea-bootstrap/src/ideabootstrap/dcv/linux/x_server.py) in `_x_server_validated`
and derives the display from the sole X socket; missing or ambiguous selections fail.
Art7's read-only probe `daeb48a1-b4d1-45fd-a183-3fa4c47b8f32` succeeded on
`:1` after login at `2026-11-26T03:10:43Z` with hardware Tesla T4 rendering.

## Separate installation activity and readiness (Issue #106)

The existing CLI SSM readiness probe now samples native process names, shared
setup service state and known log modification times. Fixed activity labels and
numeric metadata distinguish observable work, prerequisite waits and service
retries from the strict readiness result. EFS freshness considers stdout and
stderr. RES 2026.06 commit `1f526a241fb293a29fb018f08ccf81c100c05a42` log sources,
installers, package policy and reboot sequence remain unchanged, as do native
lifetime checks. There are no additional AWS calls, services or state files.
This observation cannot establish a stall from a quiet log or substitute for
actual desktop readiness; offline and live acceptance are reported separately.
