> **⭐ Part of the All-in-One [GUMA Unitree Toolkit (`guma-unitree-devkit`)](https://github.com/guma-robots/guma-unitree-devkit)** — install the complete Unitree engineering stack with one command, or try the **[Zero-Login 3D Sandbox](https://www.lllrobots.com/studio-demo/?lang=en&utm_source=github&utm_medium=module_banner)**.

<div align="center">
  <h1>Unitree Embodied Brain v1</h1>
  <p><strong>Open skill registry, JSON Schema LLM/VLM tool-calling exporter, and command trace simulator for Unitree humanoid &amp; quadruped robots.</strong></p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL_3.0-2563EB?style=flat-square" alt="License AGPL-3.0"></a>
    <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+">
    <img src="https://img.shields.io/badge/Robots-Unitree_G1_%7C_H2--X_%7C_Go2_%7C_B2-0F172A?style=flat-square" alt="Unitree Robots">
    <a href="https://github.com/guma-robots/guma-unitree-devkit"><img src="https://img.shields.io/badge/Toolkit-guma--unitree--devkit-16A34A?style=flat-square" alt="GUMA Unitree Toolkit"></a>
  </p>
  <p>
    <a href="https://www.lllrobots.com/assets/github-media/vid_g1_battle_1080p.mp4"><img src="https://www.lllrobots.com/assets/github-media/gif_g1_battle.gif" width="82%" alt="Unitree G1 Dynamic Skill Execution"></a><br>
    <sub>Click the animation to watch the full 1080p Unitree G1 arena clip</sub>
  </p>
</div>

## What It Does

- **Declarative Skill Registry**: Define robot skills, parameter bounds, and safety levels in clean JSON so LLM/VLM planners invoke validated actions.
- **JSON Schema Tool Exporter**: Automatically converts your skill catalog into standard function-calling tool schemas (zero API keys needed).
- **Command Trace Simulator**: Dry-run multi-step agent action plans with unconditional `emergency_stop` / `damping_stop` priority before touching physical hardware.

## ⚡ Quickstart

```bash
pip install --no-deps git+https://github.com/guma-robots/unitree-embodied-brain-v1.git
unitree-brain-v1 export-tools --skills examples/sample_skills_v1.json
unitree-brain-v1 simulate --skills examples/sample_skills_v1.json --commands examples/sample_command_trace_v1.json --strict
```

## 🏗️ System Architecture

<p align="center">
  <img src="https://www.lllrobots.com/assets/github-media/arch_guma_unitree_stack.png" width="96%" alt="GUMA Unitree Full-Stack Architecture">
</p>

This module powers `guma brain-v1` inside **[GUMA Unitree Toolkit](https://github.com/guma-robots/guma-unitree-devkit)**. For production voice/RAG navigation and multi-robot control, explore **[GUMA Robots Studio](https://www.lllrobots.com/en/studio.html?utm_source=github&utm_medium=readme&utm_campaign=unitree-embodied-brain-v1)**.

<details>
<summary><strong>Development &amp; Local Tests</strong></summary>

```bash
python3 -IB -m unittest discover -s tests -v
```

- Runs on Python 3.10+ standard library with zero external LLM API keys required.
- Simulation mode never sends live motor commands; verify policies in `unitree_mujoco` with hardware E-stop before live robot execution.

</details>

## License

Dual-licensed under [AGPL-3.0](LICENSE) for open-source use, with commercial licensing available from **GUMA Robots** ([`COMMERCIAL_LICENSE.md`](COMMERCIAL_LICENSE.md)).
