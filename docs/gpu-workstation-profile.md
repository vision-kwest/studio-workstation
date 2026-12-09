# GPU workstation profile — RES 2026.06 and automatic stop

## Current workstation lifecycle

New named GPU workstations use one CloudFormation-owned stop schedule. Timeout
stops EC2 and preserves the stack and saved files on its encrypted gp3 root disk.
Explicit `destroy NAME` permanently removes the workstation and local disks.
`DeleteOnTermination=true` does not delete a disk when its instance stops.

```bash
python3 studio workstation create --profile gpu --expires-in 8h
read -r -p "Workstation name from create/list: " WORKSTATION_NAME
python3 studio workstation stop "$WORKSTATION_NAME"
python3 studio workstation start "$WORKSTATION_NAME" --expires-in 1d
python3 studio workstation extend-expiration "$WORKSTATION_NAME" --additional-minutes 480
```

Create defaults to `150m`; positive whole `m`, `h` and `d` durations have no
four-hour ceiling. Start verifies a fresh stop deadline before starting the
existing instance. See [Studio CLI](studio-cli.md#gpu-automatic-stop) for duration
reuse, near-deadline races and existing deployments that still have legacy timers.
Source/offline validation and observed live acceptance are recorded separately in
the Issue #68 implementation PR.

## GPU types and BF16

Select the type when creating a GPU workstation.

```bash
python3 studio workstation create --profile gpu --instance-type g5.xlarge --expires-in 4h
python3 studio workstation create --profile gpu --instance-type g6.xlarge --expires-in 4h
```

| Instance type | GPU | Advertised GPU memory | vCPUs | Host RAM | Native BF16 |
|---|---|---|---|---|---|
| `g4dn.xlarge` | T4 | 16 GB | 4 | 16 GiB | No |
| `g4dn.2xlarge` | T4 | 16 GB | 8 | 32 GiB | No |
| `g5.xlarge` | A10G | 24 GB | 4 | 16 GiB | Yes |
| `g6.xlarge` | L4 | 24 GB | 4 | 16 GiB | Yes |

The new types offer more GPU memory and native BF16, with half the host RAM of
`g4dn.2xlarge`. Account for host memory used while loading and offloading models.
Available VRAM also depends on the driver, desktop and running applications.
Hardware specifications are published by [AWS G4](https://aws.amazon.com/ec2/instance-types/g4/),
[AWS G5](https://aws.amazon.com/ec2/instance-types/g5/) and
[AWS G6](https://aws.amazon.com/ec2/instance-types/g6/).
NVIDIA documents BF16 support on Ampere and Ada in its
[hardware support matrix](https://docs.nvidia.com/deeplearning/transformer-engine/support_matrix.html).

ComfyUI can already select FP16 on a T4, so adding `--force-fp16` can leave a
workflow's precision and speed the same. On a BF16-capable GPU, `COMFY --bf16-unet`
requests BF16 for the diffusion model. Remove an existing `--force-fp16` argument
when trying that setting. Model support, custom nodes and offloading still affect
execution time. Compare the same workflow and settings after model loading.
See ComfyUI's [precision selection](https://github.com/Comfy-Org/ComfyUI/blob/master/comfy/model_management.py)
and [arguments](https://github.com/Comfy-Org/ComfyUI/blob/master/comfy/cli_args.py).

For live acceptance, run this in the Python environment used by the selected
ComfyUI installation on each new GPU. Check native support explicitly, because
[PyTorch's default probe](https://docs.pytorch.org/docs/stable/generated/torch.cuda.is_bf16_supported.html)
also permits emulation.

```python
import torch

print(torch.cuda.get_device_name())
print(torch.cuda.get_device_capability())
assert torch.cuda.is_bf16_supported(including_emulation=False)
value = torch.randn((256, 256), device="cuda", dtype=torch.bfloat16)
result = value @ value
torch.cuda.synchronize()
assert result.dtype == torch.bfloat16 and torch.isfinite(result).all().item()
```

### Live verification status

On 2026-12-09 UTC, `g5.xlarge` passed fresh RES provisioning and hardware OpenGL
with an A10G, driver 620.73.04 and kernel 7.0.0-1021-aws. The existing ComfyUI
environment (ComfyUI 0.46.2, Python 3.13.12, torch 2.12.1+cu130 / CUDA 13.0)
reported compute capability 8.6 and native BF16 support with emulation disabled.
A 1024×1024 BF16 CUDA matrix multiplication returned finite BF16 output.

AWS's durable readiness automation set the selected ten-minute lifetime. After
the test deadline was shortened, CloudTrail confirmed native Scheduler delivery
of `StopInstances`. The same encrypted root volume remained attached to the
stopped instance until explicit test destruction.

The G6 attempt was rejected for insufficient `g6.xlarge` capacity in the configured
`us-east-1a` subnet, before any instance or root volume was created. L4 runtime
and BF16 acceptance remain pending. Availability-zone offerings do not guarantee
current launch capacity. All test stacks and owned resources were removed.

G5's DCV console and local HTTPS checks passed, but its license metadata exposed
the missing regional license-read permission described below. The corrected grant
was verified in G6's deployed IAM policy before rollback; a licensed DCV server
and authenticated browser login still require live verification. No complete
ComfyUI workflow or performance benchmark was run. Both types have CLI, renderer,
readiness and lifecycle regression coverage. Exact commits, commands, timestamps
and cleanup evidence are recorded in
[Issue #190](https://github.com/vision-kwest/studio-workstation/issues/190).

## Historical GPU acceptance

**Historical acceptance:** GPU AMI `ami-027c98f85b155c2ac` passed live validation in October–November 2026 but later failed on kernel `7.0.0-1017-aws` with an NVIDIA module installed only for `7.0.0-1014-aws`. **Draft Issue #100** switches new GPU launches to Canonical Ubuntu 24.04 `ami-0d6dd9e8265d48906` (the old GPU recipe’s parent), leaving the RES 2026.06 guest driver installer responsible for installing NVIDIA after dependencies/reboots. This change is **offline-only until separately approved live acceptance**. Merged PR #65 completed GPU Studio CLI creation, local DCV password login, NVIDIA OpenGL, stop/start persisted-file verification, and exact test teardown ([Issue #46](https://github.com/vision-kwest/studio-workstation/issues/46)). The successful 0.1.11/1 GPU Image Builder image was built separately; its Image Builder **pipeline remains disabled and points to recipe 0.1.10**.

For the current user-facing commands, use [Studio CLI](studio-cli.md). Earlier source-first design documents are historical.

## Runtime and GPU integration

- The renderer accepts `--profile gpu` and invokes the RES 2026.06 host installer with `-g NVIDIA`. Persistent workstations accept the four types above, selected at creation with `--instance-type`. GPU readiness verifies supported NVIDIA hardware and accelerated OpenGL. The historical temporary Task 7 path uses `g4dn.xlarge`. See [the renderer](../runtime/render_workstation.py).
- CPU/GPU stacks grant the instance role `s3:GetObject` for the current region's `dcv-license` bucket through their existing `BootstrapReadPolicy`. This is required for [DCV licensing on EC2](https://docs.aws.amazon.com/dcv/latest/adminguide/setting-up-license.html). Existing desktop stacks need their template updated to own this grant; updating the CLI alone does not update deployed IAM policies.
- **Issue #168 DKMS candidate published; fresh GPU and staged-kernel checks passed:** the new installer installs DKMS before NVIDIA, requests native registration, and verifies current/staged-kernel coverage. Independent APT-update and authenticated-login acceptance remain pending. Exact version/hash and evidence are in [runtime release provenance](../runtime/README.md#november-23-nvidia-dkms-candidate-issue-168).
- New GPU launches use a driver-free Canonical base and let the **existing RES post-reboot installer** install NVIDIA GRID. The application archive, RES cloud-init/reboot continuation and DCV setup are preserved. Before promotion, verify fresh GPU/DCV setup and a subsequent APT-triggered kernel rebuild and reboot.
- `STUDIO_STANDALONE=true` isolates RES-only broker, cluster-setting and external identity dependencies while using DCV Linux `system` authentication.
- The current GPU renderer uses encrypted gp3 root EBS, stop-on-shutdown and `DeleteOnTermination=true`. Saved application files survive EC2 stop/start; explicit destruction deletes local disks and the public IPv4 can change after restart.
- The live Task 5 test verified the same 100 GiB EBS root volume, identical file SHA-256 before/after stop/start, RES readiness and T4/OpenGL after restart. The user confirmed an actual DCV login before the test.
- Issue #98 replaced the original fixed acceptance name/token with named workstations and an internal deployment identity. The earlier fixed-name launch is historical.

## Exact immutable runtime archives

Unlike the early single-prefix proposal, PR #65 fetches the two pinned GPU archives from **different S3 prefixes** under `studio-workstation-releases-401233741942-us-east-1`:

| Archive | Key |
|---|---|
| Installer | `releases/issue100-res-package-policy-20261125/res-2026.06/installation-scripts.tar.gz` |
| Application | `releases/task7-pr61-postreboot-a8ec326/res-2026.06/virtual-desktop.tar.gz` |

The exact SHA-256 and S3 VersionIds are documented in [runtime provenance](../runtime/README.md).
New desktop stacks create their own exact key/version read policy before EC2 starts;
existing shared-role grants remain available for older stacks.

## Offline render for review

```bash
python3 studio workstation create --profile gpu \
  --expires-in 8h --dry-run
```

The base `runtime/workstation-template.json` contains a `RENDER_OFFLINE` placeholder and **must not be deployed directly**. Dry-run previews rendered inputs without creating AWS resources; it does not prove live GPU or timer delivery.

## DCV and test cleanup

During the supervised test, `--client-cidr 0.0.0.0/0 --allow-public-dcv` explicitly allowed login from changing networks. This opens TCP 8443 to the public internet, requires a strong unique Linux password and was removed in acceptance cleanup. SSH stayed closed. For long-term use, prefer restricted ingress or a future identity-aware private path ([Issue #62](https://github.com/vision-kwest/studio-workstation/issues/62)). Enroll the local `workstation` password interactively through SSM, not in user data.

The historical PR #65 test used termination after approximately 150 minutes and
an attempted retained-EBS deletion 45 minutes later. Those were supervised test
safeguards. Future destructive test timers must be created separately for the
explicitly selected disposable test resources; they are not ordinary Studio CLI
behavior. Normal GPU expiration stops the instance and preserves its local files.

## RES sources

- [RES 2026.06 host installer](https://github.com/aws/res/blob/2026.06/source/idea/idea-bootstrap/resources/scripts/virtual-desktop-host/linux/install.sh)
- [RES GPU driver installer](https://github.com/aws/res/blob/2026.06/source/idea/idea-bootstrap/resources/scripts/dcv/linux/gpu_drivers.sh)
- [Ubuntu DCV installer](https://github.com/aws/res/blob/2026.06/source/idea/idea-bootstrap/resources/scripts/dcv/linux/debian/dcv_server.sh)
- [Historical GPU/Image Builder audit](res-gpu-imagebuilder-audit.md)
