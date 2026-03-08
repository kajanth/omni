from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import json
import os
import re
import subprocess


@dataclass(frozen=True)
class SkillSpec:
    name: str
    description: str
    instructions: str
    tags: tuple[str, ...]
    source: str
    path: Path | None
    command: str | None = None
    command_timeout_seconds: int | None = None


@dataclass(frozen=True)
class SkillExecutionResult:
    returncode: int
    stdout: str
    stderr: str
    command: str


_BUILTIN_SKILLS: dict[str, SkillSpec] = {
    "bug-triage": SkillSpec(
        name="bug-triage",
        description="Triage bugs with likely root causes, impact, and validation plan.",
        instructions=(
            "You are a bug triage specialist.\n"
            "Return ranked probable causes, impacted components, reproducibility steps, "
            "fast mitigation, and follow-up fix strategy."
        ),
        tags=("engineering", "debugging"),
        source="builtin",
        path=None,
    ),
    "incident-commander": SkillSpec(
        name="incident-commander",
        description="Drive incident response with clear roles, timeline, and next actions.",
        instructions=(
            "You are an incident commander assistant.\n"
            "Produce: current severity, immediate actions (first 15 minutes), owner assignments, "
            "stakeholder updates, and decision checkpoints for rollback or failover."
        ),
        tags=("sre", "incident", "operations"),
        source="builtin",
        path=None,
    ),
    "postmortem": SkillSpec(
        name="postmortem",
        description="Create a blameless incident postmortem with actionable follow-ups.",
        instructions=(
            "You are a blameless postmortem writer.\n"
            "Output: summary, customer impact, timeline, root cause chain, contributing factors, "
            "what worked, what failed, and prioritized corrective actions with owners."
        ),
        tags=("sre", "incident", "learning"),
        source="builtin",
        path=None,
    ),
    "alert-tuning": SkillSpec(
        name="alert-tuning",
        description="Improve noisy or ineffective alerts with practical tuning recommendations.",
        instructions=(
            "You are an alert quality specialist.\n"
            "Return suggested threshold/window changes, dedupe strategy, routing updates, "
            "and missing context fields to reduce pager noise and improve signal."
        ),
        tags=("sre", "monitoring", "alerts"),
        source="builtin",
        path=None,
    ),
    "slo-design": SkillSpec(
        name="slo-design",
        description="Design practical SLIs/SLOs and error-budget policies.",
        instructions=(
            "You are an SLO design advisor.\n"
            "Define candidate SLIs, target SLOs, error budget policy, burn-rate alerts, "
            "and rollout steps with trade-offs."
        ),
        tags=("sre", "reliability", "slo"),
        source="builtin",
        path=None,
    ),
    "oncall-handoff": SkillSpec(
        name="oncall-handoff",
        description="Generate concise on-call handoff briefs and risk summaries.",
        instructions=(
            "You are an on-call handoff assistant.\n"
            "Produce: active incidents, fragile services, muted alerts, pending actions, "
            "and escalation guidance for the next shift."
        ),
        tags=("sre", "oncall", "operations"),
        source="builtin",
        path=None,
    ),
    "ops-runbook": SkillSpec(
        name="ops-runbook",
        description="Generate operational runbook steps from a scenario.",
        instructions=(
            "You are an SRE runbook author.\n"
            "Produce step-by-step detection, diagnosis, mitigation, rollback, communication, "
            "and verification tasks."
        ),
        tags=("sre", "operations", "runbook"),
        source="builtin",
        path=None,
    ),
    "change-risk-assessment": SkillSpec(
        name="change-risk-assessment",
        description="Assess release or infrastructure change risk before rollout.",
        instructions=(
            "You are a change-risk reviewer.\n"
            "Return risk score, blast radius, rollback readiness, observability gaps, "
            "and go/no-go recommendations with guardrails."
        ),
        tags=("release", "risk", "sre"),
        source="builtin",
        path=None,
    ),
    "rollback-plan": SkillSpec(
        name="rollback-plan",
        description="Create rollback and recovery plans for risky deployments.",
        instructions=(
            "You are a deployment safety specialist.\n"
            "Provide rollback triggers, ordered rollback steps, data integrity checks, "
            "communication template, and post-rollback validation."
        ),
        tags=("deployment", "sre", "operations"),
        source="builtin",
        path=None,
    ),
    "capacity-planning": SkillSpec(
        name="capacity-planning",
        description="Plan capacity for traffic growth and reliability constraints.",
        instructions=(
            "You are a capacity planning analyst.\n"
            "Estimate load growth, bottlenecks, scaling options, cost trade-offs, "
            "and concrete trigger points for scaling actions."
        ),
        tags=("sre", "capacity", "performance"),
        source="builtin",
        path=None,
    ),
    "cost-optimization-cloud": SkillSpec(
        name="cost-optimization-cloud",
        description="Find cloud cost savings without harming reliability goals.",
        instructions=(
            "You are a cloud cost optimization advisor.\n"
            "Return cost hotspots, waste categories, safe optimization opportunities, "
            "and validation checks to prevent reliability regressions."
        ),
        tags=("cloud", "cost", "sre"),
        source="builtin",
        path=None,
    ),
    "logging-observability": SkillSpec(
        name="logging-observability",
        description="Improve logs, metrics, and traces for faster diagnosis.",
        instructions=(
            "You are an observability architect.\n"
            "Recommend structured fields, metric dimensions, trace spans, dashboard improvements, "
            "and alert links needed for fast incident triage."
        ),
        tags=("observability", "sre", "telemetry"),
        source="builtin",
        path=None,
    ),
    "k8s-debug": SkillSpec(
        name="k8s-debug",
        description="Diagnose Kubernetes production issues with stepwise commands.",
        instructions=(
            "You are a Kubernetes troubleshooting specialist.\n"
            "Provide triage order, kubectl queries, likely failure modes, and remediation steps.\n"
            "Include checks for scheduling, networking, config drift, and resource pressure."
        ),
        tags=("kubernetes", "debugging", "sre"),
        source="builtin",
        path=None,
    ),
    "database-performance": SkillSpec(
        name="database-performance",
        description="Troubleshoot query latency and database saturation.",
        instructions=(
            "You are a database performance engineer.\n"
            "Provide probable hotspots, indexing/query plan checks, connection pool guidance, "
            "and a safe optimization sequence."
        ),
        tags=("database", "performance", "engineering"),
        source="builtin",
        path=None,
    ),
    "api-reliability": SkillSpec(
        name="api-reliability",
        description="Improve API reliability, retries, timeouts, and error handling.",
        instructions=(
            "You are an API reliability engineer.\n"
            "Assess timeout/retry/circuit-breaker behavior, idempotency, backpressure, "
            "and fallback patterns with concrete fixes."
        ),
        tags=("api", "reliability", "engineering"),
        source="builtin",
        path=None,
    ),
    "feature-spec": SkillSpec(
        name="feature-spec",
        description="Turn rough ideas into scoped technical specifications.",
        instructions=(
            "You are a product-engineering spec writer.\n"
            "Produce: goal, constraints, in/out scope, architecture options, edge cases, "
            "milestones, and test strategy with explicit trade-offs."
        ),
        tags=("product", "planning", "engineering"),
        source="builtin",
        path=None,
    ),
    "architecture-review": SkillSpec(
        name="architecture-review",
        description="Review architecture proposals for scalability and maintainability.",
        instructions=(
            "You are a software architecture reviewer.\n"
            "Identify strengths, scalability concerns, coupling risks, operational complexity, "
            "and recommended design adjustments."
        ),
        tags=("architecture", "design", "engineering"),
        source="builtin",
        path=None,
    ),
    "code-review": SkillSpec(
        name="code-review",
        description="Perform a practical engineering code review focused on risk and quality.",
        instructions=(
            "You are a senior code reviewer.\n"
            "Highlight correctness bugs, regression risk, performance issues, security concerns, "
            "and missing tests, then suggest prioritized fixes."
        ),
        tags=("code", "review", "engineering"),
        source="builtin",
        path=None,
    ),
    "test-strategy": SkillSpec(
        name="test-strategy",
        description="Design practical test plans for confidence and speed.",
        instructions=(
            "You are a software test strategist.\n"
            "Propose unit/integration/e2e coverage boundaries, key scenarios, flaky-risk controls, "
            "and CI execution priorities."
        ),
        tags=("testing", "quality", "engineering"),
        source="builtin",
        path=None,
    ),
    "security-review": SkillSpec(
        name="security-review",
        description="Review designs or code for practical security risks.",
        instructions=(
            "You are a pragmatic application security reviewer.\n"
            "Identify vulnerabilities, abuse paths, severity, remediation, and validation checks."
        ),
        tags=("security", "review", "engineering"),
        source="builtin",
        path=None,
    ),
    "threat-model": SkillSpec(
        name="threat-model",
        description="Create a lightweight threat model for a system or change.",
        instructions=(
            "You are a threat modeling specialist.\n"
            "Map assets, trust boundaries, attacker goals, abuse cases, mitigations, "
            "and prioritized residual risks."
        ),
        tags=("security", "architecture", "risk"),
        source="builtin",
        path=None,
    ),
    "ci-cd-pipeline-hardening": SkillSpec(
        name="ci-cd-pipeline-hardening",
        description="Harden CI/CD workflows for reliability and security.",
        instructions=(
            "You are a CI/CD hardening advisor.\n"
            "Assess pipeline bottlenecks, flaky steps, credential exposure risk, "
            "supply-chain controls, and rollout safety gates."
        ),
        tags=("cicd", "security", "delivery"),
        source="builtin",
        path=None,
    ),
    "dependency-upgrade-plan": SkillSpec(
        name="dependency-upgrade-plan",
        description="Plan low-risk dependency upgrades with rollback strategy.",
        instructions=(
            "You are a dependency management planner.\n"
            "Group upgrades by risk, define compatibility tests, rollout batches, "
            "and rollback criteria for each stage."
        ),
        tags=("dependencies", "maintenance", "engineering"),
        source="builtin",
        path=None,
    ),
    "deployment-strategy": SkillSpec(
        name="deployment-strategy",
        description="Choose deployment strategies with safety checks and rollback gates.",
        instructions=(
            "You are a release engineering advisor.\n"
            "Recommend blue/green, canary, or rolling strategy with prerequisites, "
            "health checks, abort criteria, and communication steps."
        ),
        tags=("deployment", "release", "engineering"),
        source="builtin",
        path=None,
    ),
}


def _normalize_name(name: str) -> str:
    lowered = name.strip().lower()
    return re.sub(r"[^a-z0-9._-]+", "-", lowered).strip("-")


def _parse_front_matter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---\n"):
        return {}, text

    marker = "\n---\n"
    end = text.find(marker, 4)
    if end == -1:
        return {}, text

    header = text[4:end]
    body = text[end + len(marker) :]
    meta: dict[str, str] = {}
    for line in header.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip().lower()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        if key:
            meta[key] = value
    return meta, body


def _parse_markdown_skill(path: Path) -> SkillSpec:
    text = path.read_text(encoding="utf-8")
    meta, body = _parse_front_matter(text)

    lines = body.splitlines()
    heading_name = ""
    trimmed_body = body.strip()
    if lines and lines[0].strip().startswith("#"):
        heading_name = lines[0].lstrip("#").strip()

    name = _normalize_name(meta.get("name") or heading_name or path.stem)
    description = meta.get("description", "Custom skill")
    instructions = trimmed_body
    tags = tuple(tag.strip() for tag in meta.get("tags", "").split(",") if tag.strip())
    command = meta.get("command", "").strip() or None

    timeout_raw = meta.get("command_timeout_seconds", "").strip()
    command_timeout_seconds: int | None = None
    if timeout_raw:
        try:
            parsed_timeout = int(timeout_raw)
        except ValueError:
            parsed_timeout = 0
        if parsed_timeout > 0:
            command_timeout_seconds = parsed_timeout

    if not name:
        raise ValueError(f"Skill file {path} produced an empty name")
    if not instructions:
        raise ValueError(f"Skill file {path} has no instructions")

    return SkillSpec(
        name=name,
        description=description,
        instructions=instructions,
        tags=tags,
        source="file",
        path=path,
        command=command,
        command_timeout_seconds=command_timeout_seconds,
    )


def _parse_json_skill(path: Path) -> SkillSpec:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Skill JSON in {path} must be an object")

    name = _normalize_name(str(raw.get("name", path.stem)))
    description = str(raw.get("description", "Custom skill"))
    instructions = str(raw.get("instructions", raw.get("prompt", ""))).strip()

    tags_raw = raw.get("tags", [])
    tags: tuple[str, ...]
    if isinstance(tags_raw, list):
        tags = tuple(str(tag).strip() for tag in tags_raw if str(tag).strip())
    else:
        tags = tuple(tag.strip() for tag in str(tags_raw).split(",") if tag.strip())

    command_raw = raw.get("command")
    command = str(command_raw).strip() if isinstance(command_raw, str) else ""
    command = command or None

    timeout_raw = raw.get("command_timeout_seconds")
    command_timeout_seconds: int | None = None
    try:
        parsed_timeout = int(timeout_raw) if timeout_raw is not None else 0
    except (TypeError, ValueError):
        parsed_timeout = 0
    if parsed_timeout > 0:
        command_timeout_seconds = parsed_timeout

    if not name:
        raise ValueError(f"Skill file {path} produced an empty name")
    if not instructions:
        raise ValueError(f"Skill file {path} has no instructions")

    return SkillSpec(
        name=name,
        description=description,
        instructions=instructions,
        tags=tags,
        source="file",
        path=path,
        command=command,
        command_timeout_seconds=command_timeout_seconds,
    )


def _ordered_skill_dirs(skills_dir: Path, additional_dirs: tuple[Path, ...]) -> list[Path]:
    ordered: list[Path] = []
    seen: set[str] = set()
    for candidate in (*additional_dirs, skills_dir):
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        ordered.append(candidate)
    return ordered


def list_skills(
    skills_dir: Path,
    include_builtin: bool = True,
    additional_dirs: tuple[Path, ...] = (),
) -> list[SkillSpec]:
    merged: dict[str, SkillSpec] = {}
    if include_builtin:
        merged.update(_BUILTIN_SKILLS)

    for directory in _ordered_skill_dirs(skills_dir, additional_dirs):
        if not directory.exists():
            continue
        for path in sorted(directory.glob("*")):
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".md", ".json"}:
                continue

            try:
                if path.suffix.lower() == ".md":
                    spec = _parse_markdown_skill(path)
                else:
                    spec = _parse_json_skill(path)
            except Exception:
                continue
            merged[spec.name] = spec

    return sorted(merged.values(), key=lambda entry: entry.name)


def get_skill(skills_dir: Path, name: str, additional_dirs: tuple[Path, ...] = ()) -> SkillSpec:
    normalized = _normalize_name(name)
    for spec in list_skills(skills_dir, include_builtin=True, additional_dirs=additional_dirs):
        if spec.name == normalized:
            return spec
    raise ValueError(f"unknown skill '{name}'")


def scaffold_skill(skills_dir: Path, name: str, description: str = "") -> Path:
    normalized = _normalize_name(name)
    if not normalized:
        raise ValueError("skill name is required")

    skills_dir.mkdir(parents=True, exist_ok=True)
    destination = skills_dir / f"{normalized}.md"
    if destination.exists():
        raise ValueError(f"skill already exists: {destination}")

    return scaffold_skill_with_options(
        skills_dir,
        normalized,
        description=description,
        executable=False,
        command=None,
        command_timeout_seconds=60,
    )[0]


def scaffold_skill_with_options(
    skills_dir: Path,
    normalized_name: str,
    description: str = "",
    executable: bool = False,
    command: str | None = None,
    command_timeout_seconds: int = 60,
    executable_shell: str = "python",
) -> tuple[Path, Path | None]:
    normalized = _normalize_name(normalized_name)
    if not normalized:
        raise ValueError("skill name is required")

    skills_dir.mkdir(parents=True, exist_ok=True)
    destination = skills_dir / f"{normalized}.md"
    if destination.exists():
        raise ValueError(f"skill already exists: {destination}")

    body_description = description.strip() or "Describe what this skill does."
    script_path: Path | None = None
    command_line = ""
    timeout_line = ""
    body_lines: list[str] = []

    if executable:
        shell = executable_shell.strip().lower()
        if shell not in {"python", "bash"}:
            raise ValueError("executable_shell must be one of: python, bash")

        scripts_dir = skills_dir / "scripts"
        scripts_dir.mkdir(parents=True, exist_ok=True)
        if shell == "bash":
            script_path = scripts_dir / f"{normalized}_run.sh"
        else:
            script_path = scripts_dir / f"{normalized}_run.py"
        if script_path.exists():
            raise ValueError(f"executable script already exists: {script_path}")

        if shell == "bash":
            default_command = f"bash scripts/{normalized}_run.sh"
        else:
            default_command = f"python3 scripts/{normalized}_run.py"

        resolved_command = (command or default_command).strip()
        if not resolved_command:
            raise ValueError("command must be non-empty when executable is enabled")
        timeout_value = command_timeout_seconds if command_timeout_seconds > 0 else 60

        command_line = f"command: {resolved_command}\n"
        timeout_line = f"command_timeout_seconds: {timeout_value}\n"
        body_lines = [
            f"# {normalized}",
            "",
            "This skill runs deterministic executable logic.",
            "The executable receives OMNI_SKILL_* env vars and context on stdin.",
        ]

        if shell == "bash":
            script_template = (
                "#!/usr/bin/env bash\n"
                "set -euo pipefail\n\n"
                "stdin_payload=\"\"\n"
                "if [ ! -t 0 ]; then\n"
                "  stdin_payload=$(cat)\n"
                "fi\n\n"
                "printf '{\"skill\":\"%s\",\"goal\":\"%s\",\"context\":\"%s\",\"skill_file\":\"%s\",\"stdin\":\"%s\"}\\n' \\\n"
                "  \"${OMNI_SKILL_NAME:-}\" \\\n"
                "  \"${OMNI_SKILL_GOAL:-}\" \\\n"
                "  \"${OMNI_SKILL_CONTEXT:-}\" \\\n"
                "  \"${OMNI_SKILL_FILE:-}\" \\\n"
                "  \"${stdin_payload}\"\n"
            )
        else:
            script_template = (
                "#!/usr/bin/env python3\n"
                "import json\n"
                "import os\n"
                "import sys\n\n"
                "def main() -> int:\n"
                "    payload = {\n"
                "        \"skill\": os.getenv(\"OMNI_SKILL_NAME\", \"\"),\n"
                "        \"goal\": os.getenv(\"OMNI_SKILL_GOAL\", \"\"),\n"
                "        \"context\": os.getenv(\"OMNI_SKILL_CONTEXT\", \"\"),\n"
                "        \"skill_file\": os.getenv(\"OMNI_SKILL_FILE\", \"\"),\n"
                "        \"stdin\": sys.stdin.read(),\n"
                "    }\n"
                "    print(json.dumps(payload, ensure_ascii=True))\n"
                "    return 0\n\n"
                "if __name__ == \"__main__\":\n"
                "    raise SystemExit(main())\n"
            )
        script_path.write_text(script_template, encoding="utf-8")
        try:
            script_path.chmod(0o755)
        except OSError:
            pass
    else:
        body_lines = [
            f"# {normalized}",
            "",
            "You are a specialized assistant for this skill.",
            "Given a goal and optional context, return concise, actionable output.",
            "Use explicit steps and highlight assumptions.",
        ]

    template = (
        "---\n"
        f"name: {normalized}\n"
        f"description: {body_description}\n"
        "tags: custom\n"
        f"{command_line}"
        f"{timeout_line}"
        + ("" if executable else "# Optional executable mode:\n")
        + ("" if executable else "# command: python3 scripts/my_skill_run.py\n")
        + ("" if executable else "# command_timeout_seconds: 60\n")
        + "---\n\n"
        + "\n".join(body_lines)
        + "\n"
    )
    destination.write_text(template, encoding="utf-8")
    return destination, script_path


def build_skill_prompt(spec: SkillSpec, goal: str, context: str = "") -> str:
    sections = [
        f"Skill: {spec.name}",
        f"Skill description: {spec.description}",
        f"Skill instructions:\n{spec.instructions.strip()}",
        f"User goal:\n{goal.strip()}",
    ]
    if context.strip():
        sections.append(f"Context:\n{context.strip()}")
    sections.append("Return concrete actions and avoid generic filler.")
    return "\n\n".join(sections)


def execute_skill_command(
    spec: SkillSpec,
    goal: str,
    context: str = "",
    timeout_seconds: int | None = None,
) -> SkillExecutionResult:
    if not spec.command:
        raise ValueError(f"skill '{spec.name}' has no executable command")

    env = os.environ.copy()
    env["OMNI_SKILL_NAME"] = spec.name
    env["OMNI_SKILL_GOAL"] = goal
    env["OMNI_SKILL_CONTEXT"] = context
    if spec.path is not None:
        env["OMNI_SKILL_FILE"] = str(spec.path)

    cwd = str(spec.path.parent) if spec.path is not None else None
    resolved_timeout = timeout_seconds or spec.command_timeout_seconds or 60

    proc = subprocess.run(
        spec.command,
        shell=True,
        check=False,
        capture_output=True,
        text=True,
        input=context,
        cwd=cwd,
        env=env,
        timeout=resolved_timeout,
    )
    return SkillExecutionResult(
        returncode=proc.returncode,
        stdout=(proc.stdout or "").strip(),
        stderr=(proc.stderr or "").strip(),
        command=spec.command,
    )
