<div align="center">
  <h1>宇树具身智能任务规划与硬安全门控沙箱（`v2.0.0`）</h1>
  <p><strong>零第三方依赖的具身任务规划器（默认零密钥离线确定性规划 + 可选本地 Ollama / OpenAI 兼容接口）、面向宇树 G1（29-DoF）/ Go2 / B2 / As2-W / H2-X 的有向无环技能 DAG 硬安全门控引擎，以及 <code>127.0.0.1</code> 浏览器交互式编排与安全审计台。</strong></p>
  <p>
    <a href="README.md">🌎 English</a> |
    <span>🇨🇳 <strong>简体中文</strong></span>
  </p>
  <p>
    <a href="LICENSE"><img src="https://img.shields.io/badge/License-AGPL_3.0-2563EB?style=flat-square" alt="AGPL-3.0 协议"></a>
    <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+"></a>
    <img src="https://img.shields.io/badge/Version-v2.0.0-16A34A?style=flat-square" alt="v2.0.0">
    <img src="https://img.shields.io/badge/Robots-G1_%7C_Go2_%7C_B2_%7C_As2--W_%7C_H2--X-0F172A?style=flat-square" alt="宇树全系机器人">
    <a href="https://github.com/guma-robots/guma-unitree-devkit"><img src="https://img.shields.io/badge/%E5%B1%9E%E4%BA%8E-GUMA_Unitree_Toolkit-F59E0B?style=flat-square" alt="GUMA Unitree Toolkit"></a>
  </p>
  <p>
    <a href="https://www.lllrobots.com/assets/github-media/vid_g1_battle_1080p.mp4"><img src="https://www.lllrobots.com/assets/github-media/gif_g1_battle.gif" width="80%" alt="宇树 G1 动态技能执行"></a><br>
    <sub>点击动图观看 1080P 宇树 G1 实拍片段</sub>
  </p>
</div>

## ⚡ 30 秒本地跑通（`v2.0.0`）

纯 **Python `3.10+` 标准库（零外部依赖、零 API Key）**：

```bash
# 1. 安装
pip install git+https://github.com/guma-robots/unitree-embodied-brain-v1.git

# 2. 离线将自然语言规划为结构化技能 DAG 并运行宇树整机硬安全门控
embodied-brain plan --robot g1 --task "Patrol zone A at 0.8 m/s, inspect target, wave greeting, then return to dock" --out plan.json --strict

# 3. 实测机型能力红线拦截（H2-X 确定性拒收空翻与舞蹈指令）
embodied-brain plan --robot h2_x --task "Perform a backflip dance at 1.5 m/s" --strict

# 4. 对任意技能 DAG JSON 执行分机型速度/负载/禁区/低电量 RTH 校验
embodied-brain validate --robot b2 --dag plan.json --battery 15 --strict

# 5. 启动零 CDN 浏览器交互式具身任务编排与安全审计台（127.0.0.1:8780）
embodied-brain serve --robot g1 --port 8780
# -> 浏览器打开 http://127.0.0.1:8780（内置 4 套测试场景、禁区地图、低电量 RTH 滑块与空格无条件急停）
```

## ✨ `v2.0.0` 核心能力

- **宇树 5 大整机硬安全门控（`robot_safety.py`）**：覆盖 **G1（29-DoF）**、**Go2**、**B2**、**As2-W** 与 **H2-X（31-DoF）**，内置 Kahn 拓扑环路检测、速度/负载硬上限、2D 禁区多边形与路径穿越检测、低电量自动返航（RTH）运动抑制、机型能力边界（H2-X 硬拦截空翻/舞蹈/高动态冲刺）及永不设闸的急停优先级。
- **确定性 + 可选 LLM 规划器（`planner.py`）**：默认 `--backend deterministic` 100% 离线零密钥运行；显式指定 `--backend ollama` 或 `--backend openai-compat` 才发请求，且大模型输出的 DAG 仍强制经过同一套不可绕过的硬安全门控。
- **零 CDN 浏览器编排与安全审计台（`sandbox_server.py`）**：严格绑定 IPv4 回环 `127.0.0.1`、`Authorization: Bearer` 鉴权、SHA-256 CSP 脚本哈希（零 `unsafe-inline`）、Host/Origin 防重绑定校验、纯 `textContent` 防 XSS，以及绕过鉴权与连接池的无条件 `POST /api/v1/estop`（空格键）。
- **100% 保留 `v1.0.0` 接口**：完整兼容 `unitree-brain-v1 export-tools` 与 `simulate` 全部 21 项既有单测。

本仓库是开源工具箱 **[GUMA Unitree Toolkit（`guma-unitree-devkit`）](https://github.com/guma-robots/guma-unitree-devkit)** 的核心模块之一。

## ⚠️ 安全与边界说明

- 默认离线模式绝不向外部 LLM 或真机电机发包；**宇树 H2-X** 仅用于双足科研与静态展示，已在硬安全表中永久禁用空翻与舞蹈技能。
- 真机执行前请务必先经 `unitree_mujoco` 仿真演练，并配备有线硬件急停开关与龙门保护吊架。

## 📄 开源协议与维护方

按 **AGPL-3.0-only** 开源（[`LICENSE`](LICENSE)），商业授权详见 [`COMMERCIAL_LICENSE.md`](COMMERCIAL_LICENSE.md)。
由 [GUMA Robots](https://www.lllrobots.com/) 维护 — 商业车队与动作软件：GUMA Robots Studio &amp; GUMA Motion Studio。
