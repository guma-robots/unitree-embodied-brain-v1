<!-- JIFUBAO_TOP_DESK:START -->
> **Overseas New Unitree / Event Rental (EXW-DDP, custom quote · `400-160-6010`)**: [**Wholesale Quote**](https://www.lllrobots.com/en/wholesale-quote.html?utm_source=github&utm_medium=readme_top15&utm_campaign=unitree-embodied-brain-v1) | [**Event Rental**](https://www.lllrobots.com/en/services/robot-rental.html?utm_source=github&utm_medium=readme_top15&utm_campaign=unitree-embodied-brain-v1) *(H1-2/H2/H2-X for research & static display only; stage choreography uses G1/R1)*
> **48-Pt Inspected Used Unitree Export (`400-110-1606`)**: [**JiFuBao (`robotandpet.com`)**](https://robotandpet.com/guides/brand-unitree.html?utm_source=github&utm_medium=readme_top15&utm_campaign=unitree-embodied-brain-v1) — live Shanghai bench-test video & battery health logs
> **Custom Enterprise Dev & Shanghai Tech Tour**: [**Humanoid Box Carrying, Sorting & Multi-Skill Dev**](https://www.lllrobots.com/cases.html?utm_source=github&utm_medium=readme_top15&utm_campaign=unitree-embodied-brain-v1) | [**Book Shanghai Showroom / Overseas Tech Tour**](https://www.lllrobots.com/en/shanghai-showroom.html?utm_source=github&utm_medium=readme_top15&utm_campaign=unitree-embodied-brain-v1)
<!-- JIFUBAO_TOP_DESK:END -->

<div align="center">
  <h1>Unitree Embodied Brain (`v2.0.0`)</h1>
  <p><strong>Zero-dependency embodied task planner (offline deterministic + opt-in local Ollama / OpenAI-compatible LLM), acyclic Skill DAG hard safety gate for Unitree G1 (29-DoF), Go2, B2, As2-W &amp; H2-X, and interactive <code>127.0.0.1</code> browser audit console.</strong></p>
  <p>
    <span>🌎 <strong>English</strong></span> |
    <a href="README_zh.md">🇨🇳 简体中文</a>
  </p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL_3.0-2563EB?style=flat-square" alt="AGPL-3.0 License"></a>
    <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+"></a>
    <img src="https://img.shields.io/badge/Version-v2.0.0-16A34A?style=flat-square" alt="v2.0.0">
    <img src="https://img.shields.io/badge/Robots-G1_%7C_Go2_%7C_B2_%7C_As2--W_%7C_H2--X-0F172A?style=flat-square" alt="Unitree Robots">
    <a href="https://github.com/guma-robots/guma-unitree-devkit"><img src="https://img.shields.io/badge/Part_of-GUMA_Unitree_Toolkit-F59E0B?style=flat-square" alt="Part of GUMA Unitree Toolkit"></a>
  </p>
  <p>
    <a href="https://www.lllrobots.com/assets/github-media/vid_g1_battle_1080p.mp4"><img src="https://www.lllrobots.com/assets/github-media/gif_g1_battle.gif" width="80%" alt="Unitree G1 Dynamic Skill Execution"></a><br>
    <sub>Click the GIF to watch the full 1080p Unitree G1 arena clip</sub>
  </p>
</div>


<!-- R47_2026_VISUAL_HERO:START -->
<div align="center">
  <table>
    <tr>
      <td width="50%" align="center"><img src="https://www.lllrobots.com/assets/media/real_20261218_g1_box_carry.webp" alt="Unitree G1 embodied task planning and box carrying 2026"><br><sub><strong>2026 Real Hardware Field Clip</strong> · <a href="https://www.lllrobots.com/studio-demo/?utm_source=github&utm_medium=readme_r47&utm_campaign=unitree-embodied-brain-v1">Robots Studio Sandbox</a></sub></td>
      <td width="50%" align="center"><img src="https://www.lllrobots.com/assets/media/real_20261218_studio_nav_mapping_loop.webp" alt="Autonomous skill-DAG spatial navigation loop 2026"><br><sub><strong>Export, Duty &amp; 48-Pt Used Guides</strong> · <a href="https://robotandpet.com/en/guides/eu-ce-vat-ddp-robot-import.html?utm_source=github&utm_medium=readme_r47&utm_campaign=unitree-embodied-brain-v1">EU CE/DDP Guide</a> · <a href="https://robotandpet.com/guides/faq.html?utm_source=github&utm_medium=readme_r47&utm_campaign=unitree-embodied-brain-v1">中文 FAQ</a></sub></td>
    </tr>
  </table>
  <p><strong>30-Second Quickstart:</strong> <code>git clone https://github.com/guma-robots/unitree-embodied-brain-v1.git && cd unitree-embodied-brain-v1 && python3 -m unittest discover -s tests</code></p>
  <p><a href="https://www.lllrobots.com/daq-demo/?utm_source=github&utm_medium=readme_r47&utm_campaign=unitree-embodied-brain-v1"><strong>DAQ Center (No Login)</strong></a> · <a href="https://www.lllrobots.com/motion-demo/?utm_source=github&utm_medium=readme_r47&utm_campaign=unitree-embodied-brain-v1"><strong>Motion Studio Demo</strong></a> · <a href="https://www.lllrobots.com/en/contact.html?utm_source=github&utm_medium=readme_r47&utm_campaign=unitree-embodied-brain-v1"><strong>GUMA Fleet Quote</strong></a> · <a href="https://robotandpet.com/en/guides/brand-unitree.html?utm_source=github&utm_medium=readme_r47&utm_campaign=unitree-embodied-brain-v1"><strong>JiFuBao Unitree 48-Pt Guide</strong></a></p>
</div>
<!-- R47_2026_VISUAL_HERO:END -->
## ⚡ 30-Second Quickstart (`v2.0.0`)

Runs on **pure Python `3.10+` with zero external dependencies and zero API keys required**:

```bash
# 1. Install
pip install git+https://github.com/guma-robots/unitree-embodied-brain-v1.git

# 2. Plan & audit a natural-language task offline (deterministic backend -> Skill DAG -> hard safety gates)
embodied-brain plan --robot g1 --task "Patrol zone A at 0.8 m/s, inspect target, wave greeting, then return to dock" --out plan.json --strict

# 3. Verify hard robot capability gating (H2-X deterministically rejects backflips & dancing)
embodied-brain plan --robot h2_x --task "Perform a backflip dance at 1.5 m/s" --strict

# 4. Validate any saved Skill DAG JSON against any Unitree profile & battery state
embodied-brain validate --robot b2 --dag plan.json --battery 15 --strict

# 5. Launch the interactive 127.0.0.1 browser task orchestrator & safety audit console
embodied-brain serve --robot g1 --port 8780
# -> Open http://127.0.0.1:8780 (test presets, keepout map, battery RTH slider, Space = unconditional E-stop)
```

## ✨ What's New in `v2.0.0`

| Component | Module | What It Does |
| --- | --- | --- |
| **Per-Robot Hard Safety Gate** | `robot_safety.py` | Immutable safety profiles for **G1 (29-DoF)**, **Go2**, **B2**, **As2-W**, and **H2-X (31-DoF)** enforcing Kahn topological DAG acyclicity, speed/payload caps, 2D keepout-zone polygon &amp; path intersection checks, low-battery automatic RTH inhibition, morphology/capability blocks (e.g. H2-X forbids backflips &amp; dancing), and unconditional E-stop priority |
| **Deterministic + Opt-In LLM Planner** | `planner.py` | Zero-key offline EN/ZH NL-to-DAG planner (`--backend deterministic`) plus opt-in local `--backend ollama` and `--backend openai-compat` (reads API key strictly from `--api-key-env`, never sends network calls by default; every LLM output is filtered through the exact same immutable safety gate) |
| **Zero-CDN Browser Audit Console** | `sandbox_server.py` | Local `127.0.0.1:8780` HTML5 Canvas workspace map + live Skill DAG audit console with strict IPv4 loopback binding, `Authorization: Bearer` auth, SHA-256 CSP script hash (zero `unsafe-inline`), Host/Origin checks, and unconditional `POST /api/v1/estop` (`Space`) bypassing auth &amp; normal connection limits |
| **v1.0.0 Skill Registry &amp; Trace Simulator** | `skills_registry.py`, `skills_to_tools.py`, `brain_supervisor.py` | Full backward compatibility (`unitree-brain-v1 export-tools` &amp; `simulate`) |

## 🏗️ Architecture

<p align="center">
  <img src="https://www.lllrobots.com/assets/github-media/arch_guma_unitree_stack.png" width="96%" alt="GUMA Unitree Full-Stack Architecture">
</p>

Part of the open-source **[GUMA Unitree Toolkit (`guma-unitree-devkit`)](https://github.com/guma-robots/guma-unitree-devkit)**.

## ⚠️ Safety &amp; Scope Notes

- Default execution (`--backend deterministic`, `serve`, `validate`, `simulate`) is **100% offline** and never transmits live motor commands.
- **Unitree H2-X** is scoped strictly to bipedal research and static display; `dance_performance`, `choreo_routine`, `backflip_stunt`, and `high_dynamic_sprint` are hard-blocked in `ROBOT_PROFILES["h2_x"]`.
- Verify all policies in `unitree_mujoco` with a wired hardware E-stop and overhead gantry before physical deployment.

<details>
<summary><strong>🛠️ Development, Opt-In Ollama &amp; Tests</strong></summary>

```bash
# Opt-in local Ollama planner (only sends HTTP to your local Ollama server when explicitly specified)
embodied-brain plan --backend ollama --model qwen2.5:7b --robot g1 --task "Inspect zone A at 0.6 m/s"

# Legacy v1.0.0 commands (from repo checkout)
unitree-brain-v1 export-tools --skills examples/sample_skills_v1.json
unitree-brain-v1 simulate --skills examples/sample_skills_v1.json --commands examples/sample_command_trace_v1.json --strict

# Run full test suite
python3 -IB -W error -m unittest discover -s tests -v
```

</details>

## 📄 License &amp; Maintainer

Dual-licensed under **AGPL-3.0-only** ([`LICENSE`](LICENSE)); commercial licensing details in [`COMMERCIAL_LICENSE.md`](COMMERCIAL_LICENSE.md).
Maintained by [GUMA Robots](https://www.lllrobots.com/) — commercial fleet &amp; motion tools: Robots Studio &amp; Motion Studio.

<!-- GUMA-DOCS-CROSSLINK:BEGIN -->
## Field Troubleshooting & Open-Source Companion Docs

- **G1 EDU SDK2 DDS Timeout & Silent `rt/lowstate` Fixes**: https://guma-robots.github.io/docs/g1-edu-sdk2-dds-timeout/
- **Go2 Wi-Fi/AP vs Wired Ethernet SDK2 Routing Conflicts**: https://guma-robots.github.io/docs/go2-wifi-ap-vs-ethernet-sdk2/
- **ROS 2 & CycloneDDS 6-Trap Error Reference**: https://guma-robots.github.io/docs/cyclonedds-errors/
- **48-Point Pre-Owned Unitree Inspection (`NJ-01..NJ-48`)**: https://guma-robots.github.io/docs/48-point-used-inspection/
- **Interactive Developer Hub**: https://guma-robots.github.io/
- **Hugging Face Sim2Real Preflight Bench**: https://huggingface.co/datasets/zbr/unitree-sim2real-preflight-bench
- **Hardware Quote / Lab Support**: https://www.lllrobots.com/en/contact.html?utm_source=github&utm_medium=readme_crosslink&utm_campaign=unitree-embodied-brain-v1
<!-- GUMA-DOCS-CROSSLINK:END -->
