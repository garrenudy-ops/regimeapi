"""Use RegimeAPI as a tool for an AI agent.

Two options, both free and keyless on the RegimeAPI side:

1. Plain function tool (runs with the standard library only):
       python examples/openai_agents_tool.py
   It fetches https://regimeapi.com/v1/brief and prints the compact brief.

2. OpenAI Agents SDK over MCP (optional; needs `pip install openai-agents`
   and an OPENAI_API_KEY):
       python examples/openai_agents_tool.py --agents
   It launches the RegimeAPI MCP server (10 tools) over stdio via uvx.

Research signals from public data only; not investment advice.
"""

from __future__ import annotations

import asyncio
import json
import sys
import urllib.request

BRIEF_URL = "https://regimeapi.com/v1/brief"


def get_market_brief() -> str:
    """Return RegimeAPI's compact cross-asset market regime brief as a JSON string.

    Fields include as_of, composite_score, regime (RISK_ON / NEUTRAL / DEFENSIVE),
    event_risk, macro_summary, net_liquidity_usd_b, liquidity_regime,
    crowded_futures, crypto_regime, top_edgar_catalysts, and active_triggers.
    """
    req = urllib.request.Request(
        BRIEF_URL,
        headers={"User-Agent": "regimeapi-examples/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.dumps(json.load(resp))


async def run_with_agents_sdk() -> None:
    try:
        from agents import Agent, Runner
        from agents.mcp import MCPServerStdio
    except ImportError:
        sys.exit("openai-agents is not installed. Run: pip install openai-agents")

    async with MCPServerStdio(
        name="RegimeAPI",
        params={"command": "uvx", "args": ["--from", "regimeapi", "regimeapi-mcp"]},
        client_session_timeout_seconds=30,
    ) as server:
        tools = await server.list_tools()
        print("RegimeAPI MCP tools:", ", ".join(t.name for t in tools))
        agent = Agent(
            name="Market regime analyst",
            instructions=(
                "Use the RegimeAPI tools. Start with get_market_brief, then drill into "
                "get_macro_signals, get_fed_liquidity, get_cftc_positioning, "
                "get_crowding_alerts, get_crypto_regime, get_sec_filings, or "
                "get_regime_history as needed. Cite as_of dates. Research, not advice."
            ),
            mcp_servers=[server],
        )
        result = await Runner.run(agent, "What is the current cross-asset market regime and why?")
        print(result.final_output)


def main() -> None:
    if "--agents" in sys.argv[1:]:
        asyncio.run(run_with_agents_sdk())
        return
    brief = json.loads(get_market_brief())
    print(json.dumps(brief, indent=2))
    print(
        f"\nregime={brief.get('regime')} composite_score={brief.get('composite_score')} "
        f"as_of={brief.get('as_of')}"
    )


if __name__ == "__main__":
    main()
