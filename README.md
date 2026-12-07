# Unitree Single-Robot Skill Registry & Supervisor Skeleton (`v1.0.0`)

This repository directly provides a **zero-dependency v1.0 single-robot skill registry, deterministic JSON Schema tool exporter, fail-closed safety-gated executor, and offline finite-state supervisor** for **Unitree G1 EDU and H2 EDU** educational and research workflows in 2026. Maintained by **GUMA Robots** (Shanghai)—builders of **GUMA Robots Studio** and **GUMA Motion Studio**—this AGPL-3.0 package ships **21 passing offline unit tests**, enforces strict non-bool/finite-math parameter validation and unconditional E-stop latching, and contains **zero LLM API keys, zero proprietary prompts, and zero production multimodal runtime code**.

## 1. Architecture, Safety Gate & Dual-License Diagrams

![Unitree Single-Robot Skill Registry and Supervisor Skeleton](docs/arch_pipeline.svg)

![Fail-Closed Safety and Pre-Flight Boundary](docs/safety_gate_flow.svg)

![Open-Source Scope vs Commercial Studio Products](docs/opencore_scope.svg)

## 2. Historical v1.0 Educational Skeleton (`AGPL-3.0`) vs. Current `GUMA Robots Studio`

| Capability | Open-Source v1.0 Skeleton (`AGPL-3.0` — This Repo) | Optional Commercial `GUMA Robots Studio` (`Pro` / `Enterprise`) |
| --- | --- | --- |
| **Skill Registry & Schema Export** | Included: typed `string/number/integer/boolean` registry & deterministic JSON Schema export | Commercial multi-robot fleet orchestration and production skill libraries under written SLA |
| **Safety-Gated Execution** | Included: offline `read_only_mode` guard, unconditional E-stop latching & heartbeat watchdog | Full commercial fleet deployment, semantic mapping & 6 geofence tools shown in recorded demos |
| **LLM / Hardware Integration** | Offline trace simulator only (zero API keys, zero live LLM endpoints, zero live actuator links) | Turnkey commercial software suite and complete Unitree robot supply under approved written terms |

## 3. Quick Usage (Zero External Dependencies)

```bash
# 1. Run all 21 deterministic offline unit tests
python3 -IB -m unittest discover -s tests -v

# 2. Export the sample v1.0 skill catalog as deterministic JSON Schema tools
PYTHONPATH=src python3 -B -m embodied_brain_v1.cli export-tools --skills examples/sample_skills_v1.json

# 3. Simulate a deterministic command trace with --strict exit-code gating
PYTHONPATH=src python3 -B -m embodied_brain_v1.cli simulate --skills examples/sample_skills_v1.json --commands examples/sample_command_trace_v1.json --strict
```

## 4. Honest Engineering & Historical Scope Boundaries

- **Historical May–July 2026 v1.0 Single-Robot Skeleton**: This repository is a clean-room educational single-robot skill-routing architecture. It deliberately excludes active commercial multi-agent orchestration, proprietary prompts, and external API credentials.

- **Offline Simulation Only**: No live robot actuators, ROS 2 topics, or external LLM services are invoked by this package. Physical deployment on **Unitree G1 EDU** or **H2 EDU** requires `unitree_mujoco` dry-run validation, a load-rated overhead gantry, and a wired hardware emergency stop.

## 5. Dual Licensing, Unitree Complete-Robot Quotes & Live Demos

- **AGPL-3.0 vs. Optional Commercial License**: All code, schemas, documentation, tests, and original SVG diagrams (`docs/*.svg`) are licensed under **AGPL-3.0** ([`LICENSE`](LICENSE)). Organizations requiring proprietary closed-source licensing or current commercial **GUMA Robots Studio** deployments may review [`COMMERCIAL_LICENSE.md`](COMMERCIAL_LICENSE.md).

- **Written Quote Within 1 Business Day (EXW / FOB / DDP)**: <https://www.lllrobots.com/en/contact.html?source=g1-edu&utm_source=github&utm_medium=readme&utm_campaign=unitree-embodied-brain-v1#rfq-form>

- **Zero-Login 25,645-Point 3D Virtual Sandbox**: <https://www.lllrobots.com/studio-demo/?lang=en&utm_source=github&utm_medium=readme&utm_campaign=unitree-embodied-brain-v1>

- **Unitree Robotics Experience Center Shanghai**: <https://www.lllrobots.com/en/shanghai-showroom.html?utm_source=github&utm_medium=readme&utm_campaign=unitree-embodied-brain-v1> (1F, Bldg 3, Zone B, Lane 188 Yizhou Rd, Shanghai)

- **Overseas WhatsApp Business Desk**: [+86 199 0379 9558](https://wa.me/8619903799558?text=Hi%20GUMA%20Robots%2C%20I%20found%20unitree-embodied-brain-v1%20on%20GitHub%20and%20would%20like%20commercial%20terms%20and%20a%20Unitree%20quote.) · **Direct Hotline**: `+86 400-160-6010`

## 6. License

All source code, schemas, documentation, tests, synthetic fixtures, and original SVG diagrams (`docs/*.svg`) in this repository are licensed under **GNU AGPL-3.0** ([`LICENSE`](LICENSE)). Optional commercial licensing and paid software/hardware services are described separately in [`COMMERCIAL_LICENSE.md`](COMMERCIAL_LICENSE.md).
