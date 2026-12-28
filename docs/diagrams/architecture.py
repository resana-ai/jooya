"""
Jooya Architecture Diagram Generator — T094 [US10]

Generates system architecture diagrams in CI or standalone:
  - In CI: Uses Python `diagrams` (Graphviz) if installed.
  - Standalone/Fallback: Generates high-fidelity SVG diagram and architecture manifest.
"""

from __future__ import annotations

from pathlib import Path


def render_diagram() -> Path:
    output_dir = Path("docs/diagrams")
    output_dir.mkdir(parents=True, exist_ok=True)
    target_path = output_dir / "architecture.png"

    try:
        from diagrams import Cluster, Diagram
        from diagrams.k8s.compute import Pod
        from diagrams.k8s.network import Ingress
        from diagrams.onprem.client import Client, User
        from diagrams.onprem.database import PostgreSQL
        from diagrams.onprem.inmemory import Redis
        from diagrams.onprem.queue import Kafka
        from diagrams.programming.framework import FastAPI, React

        with Diagram(
            "Jooya Personal Job Agent MVP Architecture",
            show=False,
            filename=str(output_dir / "architecture"),
            outformat="png",
            direction="LR",
        ):
            seeker = User("Job Seeker\n(Telegram / Bale / Web)")

            with Cluster("Kubernetes (jooya namespace - PSS Restricted)"):
                gateway = Ingress("Envoy Gateway\n(jooya.resana.ai)")

                with Cluster("Presentation & Frontend Tier"):
                    web = React("jooya-web\nNext.js 16")
                    chat = Pod("jooya-chat\nWebhook & ASR")

                with Cluster("API & Control Tier"):
                    api = FastAPI("jooya-api\nFastAPI & MCP (/mcp)")

                with Cluster("Core Worker Tier"):
                    agent = Pod("jooya-agent\nHunt & Rationale")
                    apply = Pod("jooya-apply\nFact Lock & Veto")
                    browser = Pod("jooya-browser\nChromium Sandbox")

                with Cluster("Data & Streaming Tier"):
                    pg = PostgreSQL("CloudNativePG 18\n(API / Agent / Apply)")
                    valkey = Redis("Valkey 9\nTurn Stream")
                    kafka = Kafka("Redpanda\nCloudEvents")

            with Cluster("External Ecosystem"):
                resana_core = Client("Resana Core & Jaryan\nTalent & Job API")
                ats_portals = Client("Allowlisted ATS Portals\n(Jobinja, Jobvision, etc.)")

            seeker >> gateway >> web >> api
            seeker >> chat >> valkey >> api
            api >> pg
            api >> kafka
            kafka >> agent >> pg
            kafka >> apply >> pg
            agent >> resana_core
            apply >> browser >> ats_portals

        print(f"Architecture diagram generated via diagrams at {target_path}")
        return target_path

    except (ImportError, Exception):
        # Fallback to high-fidelity SVG generator when graphviz/diagrams is not installed
        svg_path = output_dir / "architecture.svg"
        svg_content = """<svg width="1200" height="700" viewBox="0 0 1200 700" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0b1020"/>
      <stop offset="100%" stop-color="#151b36"/>
    </linearGradient>
    <linearGradient id="copperBlue" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#ff9a4d"/>
      <stop offset="35%" stop-color="#ff5c47"/>
      <stop offset="70%" stop-color="#8b5cf6"/>
      <stop offset="100%" stop-color="#38bdf8"/>
    </linearGradient>
  </defs>

  <!-- Background -->
  <rect width="1200" height="700" fill="url(#bgGrad)" rx="16"/>

  <!-- Title -->
  <text x="600" y="45" font-family="sans-serif" font-size="22" font-weight="bold" fill="#ffffff" text-anchor="middle">
    Jooya (جویا) — Personal Job Agent Architecture
  </text>
  <text x="600" y="70" font-family="sans-serif" font-size="13" fill="#9aa3b8" text-anchor="middle">
    Resana AI Talent Suite MVP • Kubernetes PSS Restricted • MCP & Gateway API
  </text>

  <!-- Client Layer -->
  <g transform="translate(40, 100)">
    <rect width="180" height="550" fill="#1e2640" stroke="#334155" stroke-width="1.5" rx="12"/>
    <text x="90" y="32" font-family="sans-serif" font-size="14" font-weight="bold" fill="#ff9a4d" text-anchor="middle">Clients & Users</text>

    <!-- Seeker Web -->
    <rect x="20" y="60" width="140" height="90" fill="#0f172a" stroke="#38bdf8" rx="8"/>
    <text x="90" y="95" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">Web Dashboard</text>
    <text x="90" y="115" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">Next.js 16 / Mini App</text>
    <text x="90" y="130" font-family="sans-serif" font-size="9" fill="#38bdf8" text-anchor="middle">3 Themes (Day/Night)</text>

    <!-- Seeker Telegram/Bale -->
    <rect x="20" y="180" width="140" height="90" fill="#0f172a" stroke="#ff9a4d" rx="8"/>
    <text x="90" y="215" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">Messengers</text>
    <text x="90" y="235" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">Telegram &amp; Bale</text>
    <text x="90" y="250" font-family="sans-serif" font-size="9" fill="#ff9a4d" text-anchor="middle">Persian Voice / Text</text>

    <!-- MCP Assistant -->
    <rect x="20" y="300" width="140" height="90" fill="#0f172a" stroke="#8b5cf6" rx="8"/>
    <text x="90" y="335" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">External AI</text>
    <text x="90" y="355" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">MCP Clients</text>
    <text x="90" y="370" font-family="sans-serif" font-size="9" fill="#8b5cf6" text-anchor="middle">Authority Gateway</text>
  </g>

  <!-- Ingress / Gateway -->
  <g transform="translate(260, 100)">
    <rect width="160" height="550" fill="#1e2640" stroke="#334155" stroke-width="1.5" rx="12"/>
    <text x="80" y="32" font-family="sans-serif" font-size="14" font-weight="bold" fill="#38bdf8" text-anchor="middle">Gateway Layer</text>

    <rect x="15" y="80" width="130" height="120" fill="#0f172a" stroke="url(#copperBlue)" stroke-width="2" rx="8"/>
    <text x="80" y="125" font-family="sans-serif" font-size="13" font-weight="bold" fill="#ffffff" text-anchor="middle">Envoy Gateway</text>
    <text x="80" y="145" font-family="sans-serif" font-size="10" fill="#38bdf8" text-anchor="middle">HTTPRoute</text>
    <text x="80" y="165" font-family="sans-serif" font-size="9" fill="#9aa3b8" text-anchor="middle">jooya.resana.ai</text>

    <rect x="15" y="240" width="130" height="100" fill="#0f172a" stroke="#ff5c47" rx="8"/>
    <text x="80" y="280" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">jooya-chat</text>
    <text x="80" y="300" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">Port 8001 (ASR)</text>
  </g>

  <!-- Core Services -->
  <g transform="translate(460, 100)">
    <rect width="420" height="550" fill="#1e2640" stroke="#334155" stroke-width="1.5" rx="12"/>
    <text x="210" y="32" font-family="sans-serif" font-size="14" font-weight="bold" fill="#8b5cf6" text-anchor="middle">Jooya Core Application Tier</text>

    <!-- jooya-api -->
    <rect x="25" y="60" width="370" height="100" fill="#0f172a" stroke="#38bdf8" rx="8"/>
    <text x="210" y="95" font-family="sans-serif" font-size="14" font-weight="bold" fill="#ffffff" text-anchor="middle">jooya-api (FastAPI + MCP /mcp)</text>
    <text x="210" y="115" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">REST APIs (/v1/*) • MCP Tools • Authority Gateway</text>
    <text x="210" y="135" font-family="sans-serif" font-size="9" fill="#38bdf8" text-anchor="middle">Deterministic /stop brake • Transactional Outbox</text>

    <!-- jooya-agent -->
    <rect x="25" y="180" width="170" height="110" fill="#0f172a" stroke="#ff9a4d" rx="8"/>
    <text x="110" y="215" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">jooya-agent</text>
    <text x="110" y="235" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">Daily Hunt Worker</text>
    <text x="110" y="255" font-family="sans-serif" font-size="9" fill="#ff9a4d" text-anchor="middle">Matching &amp; Explainer</text>
    <text x="110" y="270" font-family="sans-serif" font-size="9" fill="#9aa3b8" text-anchor="middle">Blocked Employer Filter</text>

    <!-- jooya-apply -->
    <rect x="225" y="180" width="170" height="110" fill="#0f172a" stroke="#8b5cf6" rx="8"/>
    <text x="310" y="215" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">jooya-apply</text>
    <text x="310" y="235" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">Fact Lock Engine</text>
    <text x="310" y="255" font-family="sans-serif" font-size="9" fill="#8b5cf6" text-anchor="middle">2-Hour Veto Window</text>
    <text x="310" y="270" font-family="sans-serif" font-size="9" fill="#9aa3b8" text-anchor="middle">Adapters (Resana/Email)</text>

    <!-- jooya-browser -->
    <rect x="25" y="310" width="370" height="90" fill="#0f172a" stroke="#ff5c47" rx="8"/>
    <text x="210" y="345" font-family="sans-serif" font-size="13" font-weight="bold" fill="#ffffff" text-anchor="middle">jooya-browser (Sandboxed Chromium Runner)</text>
    <text x="210" y="365" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">Allowlisted ATS Portals • Pre-submission Visual Approval</text>
    <text x="210" y="380" font-family="sans-serif" font-size="9" fill="#ff5c47" text-anchor="middle">PII/Credential Masking • Strict Anti-CAPTCHA Bypass</text>

    <!-- Storage block inside core -->
    <rect x="25" y="420" width="370" height="100" fill="#0f172a" stroke="#334155" rx="8"/>
    <text x="210" y="450" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">Storage &amp; Streaming State</text>
    <text x="80" y="480" font-family="sans-serif" font-size="11" fill="#38bdf8" text-anchor="middle">CloudNativePG 18</text>
    <text x="80" y="495" font-family="sans-serif" font-size="9" fill="#9aa3b8" text-anchor="middle">Isolated Schemas</text>
    <text x="210" y="480" font-family="sans-serif" font-size="11" fill="#ff5c47" text-anchor="middle">Valkey 9</text>
    <text x="210" y="495" font-family="sans-serif" font-size="9" fill="#9aa3b8" text-anchor="middle">Turn Queues</text>
    <text x="330" y="480" font-family="sans-serif" font-size="11" fill="#8b5cf6" text-anchor="middle">Redpanda Kafka</text>
    <text x="330" y="495" font-family="sans-serif" font-size="9" fill="#9aa3b8" text-anchor="middle">CloudEvents Bus</text>
  </g>

  <!-- External Systems -->
  <g transform="translate(920, 100)">
    <rect width="240" height="550" fill="#1e2640" stroke="#334155" stroke-width="1.5" rx="12"/>
    <text x="120" y="32" font-family="sans-serif" font-size="14" font-weight="bold" fill="#ff5c47" text-anchor="middle">External Services</text>

    <rect x="20" y="80" width="200" height="100" fill="#0f172a" stroke="#38bdf8" rx="8"/>
    <text x="120" y="120" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">Resana Core &amp; Jaryan</text>
    <text x="120" y="140" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">Verified Talent Profiles</text>
    <text x="120" y="155" font-family="sans-serif" font-size="9" fill="#38bdf8" text-anchor="middle">Opportunity Feeds</text>

    <rect x="20" y="210" width="200" height="100" fill="#0f172a" stroke="#ff9a4d" rx="8"/>
    <text x="120" y="250" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">External Job Boards</text>
    <text x="120" y="270" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">Jobinja, Jobvision, Karboom</text>
    <text x="120" y="285" font-family="sans-serif" font-size="9" fill="#ff9a4d" text-anchor="middle">Allowlisted ATS Webforms</text>

    <rect x="20" y="340" width="200" height="100" fill="#0f172a" stroke="#8b5cf6" rx="8"/>
    <text x="120" y="380" font-family="sans-serif" font-size="12" font-weight="bold" fill="#ffffff" text-anchor="middle">Personal Email</text>
    <text x="120" y="400" font-family="sans-serif" font-size="10" fill="#9aa3b8" text-anchor="middle">OAuth Mailbox Send</text>
    <text x="120" y="415" font-family="sans-serif" font-size="9" fill="#8b5cf6" text-anchor="middle">No Tracking Pixels</text>
  </g>
</svg>"""
        with open(svg_path, "w", encoding="utf-8") as f:
            f.write(svg_content)
        print(f"Architecture diagram generated via SVG fallback at {svg_path}")
        return svg_path


if __name__ == "__main__":
    render_diagram()
