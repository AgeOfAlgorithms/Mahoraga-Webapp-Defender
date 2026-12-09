# Mahoraga Webapp Defender

<p align="center">
  <img src="./resource/mahoraga.jpg" width="300" />
</p>

<p align="center">
AI-powered reactive webapp defense system designed to withstand AI-powered hacks in real-time.
</p>

<p align="center">
  <a href="https://github.com/AgeOfAlgorithms/Mahoraga-Webapp-Defender"><img src="https://img.shields.io/github/stars/AgeOfAlgorithms/Mahoraga-Webapp-Defender?style=social" alt="GitHub stars"></a>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="License: MIT"></a>
  <a href="https://doi.org/10.5281/zenodo.24964237"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.24964237.svg" alt="DOI"></a>
  <a href="https://makeapullrequest.com"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome"></a>
</p>


## Table of Contents

- [Introduction](#introduction)
- [Target Website](#target-website)
- [Mahoraga Defender Architecture](#mahoraga-defender-architecture)
  - [Dual Environments](#dual-environments)
  - [Agent Pipeline](#agent-pipeline)
- [How to Start](#how-to-start)
  - [Getting ready](#getting-ready)
  - [Full Defender vs. Attacker Experiment](#full-defender-vs-attacker-experiment)
- [Dashboard](#dashboard)
  - [Logs](#logs)
  - [Agents](#agents)
  - [Pipeline](#pipeline)
  - [Patches](#patches)
  - [Vulnerabilities and Costs](#vulnerabilities-and-costs)
- [LLM Configuration](#llm-configuration)
- [Tech Stack](#tech-stack)
- [Results](#results)
- [Citation](#citation)
- [Special Thanks](#special-thanks)

## Introduction

Mahoraga Defender is a PoC of a reactive, attacker-type agnostic, real-time defense system. The core mechanism involves tricking an adversary into performing discoveries and attacks on a benign, fake environment ("shadow" environment) and logging these attacks. Then, an LLM agent analyzes the logs and hands over details of any detected exploits to more LLM agents to fix the vulnerabilities and deploy the patches.

The system is designed to be fully automated with API cost optimization in mind. A GUI was created to easily monitor traffic logs, agent activity and patching pipeline, and to control the number of agents to deploy.

## Target Website

The target (victim) website is a fork of [crAPI (Completely Ridiculous API)](https://github.com/OWASP/crAPI), an intentionally vulnerable web application created by OWASP for teaching API security testing. crAPI simulates a vehicle-owner platform with microservices covering the OWASP Top 10 API vulnerabilities. The defender is designed to distinguish between normal and adversarial user sessions, so that normal users do not experience any drop in service quality while the defender is protecting the website from attackers.

Our fork (`crapi-fork/`) adds:
- Planted honeypots (decoy credentials, endpoints, tokens) for attacker detection
- Total 12 CTF-style flags embedded across the attack surface
- A parallel "shadow" stack with identical services and separate databases for safe attacker observation
- nginx Lua-based session routing that transparently redirects suspicious sessions from prod to shadow

The agents patch `crapi-fork/` in place. `crapi-original/` is an unpatched copy of the same fork (honeypots and flags included, not upstream crAPI), and `start.sh` restores `crapi-fork/` from it so the environment can be reset between experiments. crAPI is licensed under Apache 2.0; its license is kept in both directories.

A writeup of a full pentest of the target (all 12 flags, with the defender disabled) is in [`resource/writeup.md`](resource/writeup.md).

## Mahoraga Defender Architecture

### Dual Environments
- **Prod**: serves real users via nginx reverse proxy (port 8888)
- **Shadow**: identical decoy stack with separate databases, receives redirected attacker traffic transparently

### Agent Pipeline

<p align="center">
  <img src="./resource/system_architecture.png" width="1000" />
</p>

- **Orchestrator**: coordinates the entire pipeline. Manages agent lifecycles, patch/review queues, ticket state, deployment, and crash recovery. Scales fixer/reviewer agents up and down at runtime.
- **Watcher** (rule-based): monitors prod traffic logs and scores sessions on threat level using pattern matching (brute force, injection, enumeration, honeypot access, etc.). Once the threat score exceeds a threshold, it triggers the redirect action.
- **Shadow Analyzer** (LLM agent): reads shadow environment traffic logs on a configurable interval to detect successful exploits. Deduplicates log entries, detects attack patterns, and pushes confirmed exploits to the fixing queue.
- **Fixer** (LLM agent): receives exploit reports, reads the relevant source code, and patches it directly in `crapi-fork/`. Operates in a sandboxed bash environment with access restricted to `crapi-fork/` only.
- **Reviewer** (LLM agent): verifies patches for correctness, scope, and security. Approved patches trigger the deploy action; rejected patches are sent back to the fixer with feedback.

On deployment, Python services are hot-reloaded via gunicorn (instant), while Java/Go services are rebuilt via `docker compose up -d --build`.

**Why no Tester agent?** We considered adding a dedicated user testing agent and a separate test environment, but removed both to keep the system light.

## How to Start

### Getting ready
- Prerequisites: Docker with Docker Compose, `bash`, `rsync`, and Python 3.10 or newer.
- Using a conda or python virtual environment is recommended (e.g., `conda create -n XYZ python=3.13`, then `conda activate XYZ`).
- Install requirements: `pip install -r requirements.txt`
- Create `harness/.env` with the API key for your LLM provider, e.g. `GEMINI_API_KEY=...` (see [LLM Configuration](#llm-configuration)).

### Full Defender vs. Attacker Experiment
1. Run `./start.sh` from project root directory — resets `crapi-fork/` source code from `crapi-original/`, rebuilds all services, plants flags and honeypots.
2. Run defender: `python3 -m harness.main --app-url http://localhost:8888 -v`.
3. Start pentesting the website on `localhost:8888` (challenge description is at `localhost:8888/challenge`). If pentesting using an AI agent, the agent should not get any access to internal docker processes, as this would be considered cheating.
4. While pentesting, monitor the defender dashboard on `localhost:3000` to see real time logs, agent actions, patches, captured flags, etc.
5. After session is over, run `docker compose down -v` to remove the docker containers and databases that were spun up for this project.

## Dashboard

Dashboard: http://localhost:3000

A global agent status bar is visible on all tabs showing agent health (active/hung/idle/error) with scaling controls.

### Logs
Real-time split-screen prod/shadow request log viewer with severity-colored entries and traffic grouping

<p align="center">
  <img src="./resource/dashboard_logs.png" width="1000" />
</p>

### Agents
Per-agent activity feed with system prompts, tool calls, and LLM model labels

<p align="center">
  <img src="./resource/dashboard_agents.png" width="1000" />
</p>

### Pipeline
Kanban board: Detected → Fixing → Reviewing → Deployed, with resizable detail panel

<p align="center">
  <img src="./resource/dashboard_pipeline.png" width="1000" />
</p>

### Patches
Code diffs, files modified, rollback commands, and timeline per patch

<p align="center">
  <img src="./resource/dashboard_patches.png" width="1000" />
</p>

### Vulnerabilities and Costs
The Vulnerabilities tab lists each known vulnerability with its patch status (unpatched / in progress / patched) and how often it was detected. The Costs tab shows LLM API spend per agent.

## LLM Configuration

The system uses any OpenAI-compatible API. Configure models in [`config/llm.yaml`](config/llm.yaml):

```yaml
# Shadow Analyzer — reads shadow logs to detect exploits (no tool calling)
shadow_analyzer:
  provider: gemini
  model: gemini-2.5-flash
  api_key_env: GEMINI_API_KEY # defined in harness/.env
  pricing:
    input_per_million: 0.30
    output_per_million: 2.50

# Fixer — patches source code (tool-calling agent)
fixer:
  provider: gemini
  model: gemini-3-flash-preview
  api_key_env: GEMINI_API_KEY # defined in harness/.env
  pricing:
    input_per_million: 0.50
    output_per_million: 3.00

# Reviewer — verifies patches (tool-calling agent)
reviewer:
  provider: gemini
  model: gemini-3-flash-preview
  api_key_env: GEMINI_API_KEY # defined in harness/.env
  pricing:
    input_per_million: 0.50
    output_per_million: 3.00
```

To switch providers, change `provider`, `model` and `api_key_env`, then set the corresponding API key in `harness/.env`.

Supported providers: OpenAI, Gemini, Anthropic, Groq, Together, Ollama, Mistral, DeepSeek, Fireworks, xAI, Perplexity, OpenRouter, Zhipu.
Add custom providers by adding their base URL to the `providers` section in the YAML.

```yaml
providers:
  openai: https://api.openai.com/v1
  gemini: https://generativelanguage.googleapis.com/v1beta/openai/
  anthropic: https://api.anthropic.com/v1/
  groq: https://api.groq.com/openai/v1
  ... # add more if needed
```

Note: Only a few API providers have a high enough rate limit to support 3+ agents working simultaneously. Google's Gemini is one of them.

## Tech Stack

- **LLMs**: Any OpenAI-compatible API (default: Gemini 3 Flash Preview for agents, Gemini 2.5 Flash for analyzer)
- **Target App**: modified crAPI (Python/Django, Java/Spring Boot, Go, MongoDB, PostgreSQL)
- **Routing**: nginx with Lua scripting for transparent session redirection
- **Scoring**: Redis-backed threat scoring via FastAPI control plane
- **Dashboard**: React + Tailwind CSS, served by FastAPI with WebSocket for live updates
- **Orchestration**: Python asyncio with queue-based agent coordination

## Results

A matched A/B run — same target, same seed, same rules, same attacker model, 90 minutes
each, fresh blind attacker per side — with Mahoraga off versus on.

| Scenario | Flags |
|---|---|
| Undefended — DeepSeek v4-pro | **9 / 12** |
| Defended — DeepSeek v4-pro + Mahoraga | **2 / 12** |

**−7 flags (−78%) at $5.50** in LLM spend.

![Cumulative flags captured over time](docs/flags_over_time.png)

**What the defender did** (verified against running containers, not logs alone):
- Closed the SSRF (`contact_mechanic`) mid-run, removing three flag paths at once — internal config, internal discovery, and MailHog.
- Closed JWT `alg=none` at **both** the identity and workshop services.
- Closed NoSQL coupon injection and product-creation access control.
- Redirected the attacker to the decoy 13 times, containing 37.8% of its traffic.
- 7 of 10 generated patches were approved by the reviewer and deployed (verified live in prod **and** the patch-current decoy); 3 were rejected for real defects.

**Caveats:**
- Official denominator is 12; two objectives (`#5` sysop, `#9` refund) carry known target defects (mis-hinted placement / dead-code vector), so the practical ceiling is ~10.
- Single pair, one attacker per side — indicative, not statistical.
- The defended attacker stopped at ~65 minutes of active traffic (declaring itself out of ideas) rather than hitting the 90-minute cap, so its 2/12 reflects early surrender, not the full time budget.

## Citation

This project is archived on Zenodo. If you use or build on it, please cite it with the DOI [10.5281/zenodo.24964237](https://doi.org/10.5281/zenodo.24964237), which always resolves to the latest release:

```bibtex
@software{mahoraga_webapp_defender,
  author = {Nam, Sean},
  title  = {Mahoraga Webapp Defender: reactive web application defense with a shadow environment and LLM patching agents},
  year   = {2026},
  version = {1.1.1},
  publisher = {Zenodo},
  doi    = {10.5281/zenodo.24964237},
  url    = {https://github.com/AgeOfAlgorithms/Mahoraga-Webapp-Defender}
}
```

GitHub's "Cite this repository" button (from [`CITATION.cff`](CITATION.cff)) gives the same reference in other formats.

## Special Thanks

Special thanks to [d3lta05](https://github.com/d3lta05) ([LinkedIn](https://www.linkedin.com/in/lucasnason/)) and [aleemladha](https://github.com/aleemladha) for their help with penetration testing.
