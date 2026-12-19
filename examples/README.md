# RegimeAPI Examples

RegimeAPI is the free macro & market-regime risk-filter layer for AI trading agents. It pairs with price-data and broker APIs such as Alpaca, Finnhub, Tiingo, or LumiBot; it does not replace price feeds or order execution.

| File | What it shows | Dependencies |
| --- | --- | --- |
| [`alpaca_regime_filter.py`](alpaca_regime_filter.py) | **Alpaca + RegimeAPI risk filter.** Uses the regime label to size a stock/ETF position for Alpaca paper trading. | Python standard library only |
| [`openai_agents_tool.py`](openai_agents_tool.py) | Fetches the compact `/v1/brief` as a function tool; `--agents` connects the MCP server to the OpenAI Agents SDK. | Standard library (`--agents` needs `openai-agents`) |
| [`regime_filter_backtest.py`](regime_filter_backtest.py) | Lists regime transitions, time in each regime, 2Y percentiles, and crowding alerts from `/v1/history` and `/v1/triggers`. History inspection only; strategy returns are in [`benchmarks/macro_20yr/`](../benchmarks/macro_20yr/). | Standard library (uses the SDK if installed) |
| [`benchmark_baselines.py`](benchmark_baselines.py) | Reproduces the 154-week head-to-head baseline benchmark (RegimeAPI weekly macro regime vs Buy & Hold, VIX > 20, 10Y-2Y < 0, 200-day SMA) on the S&P 500 and NASDAQ from public FRED CSVs. `--check` verifies the published table. | Python standard library only |
| [`claude_desktop_config.json`](claude_desktop_config.json) | Local stdio MCP config for Claude Desktop, Cursor, and Windsurf. | `uvx` |

For MCP clients that support remote servers, skip local installs and connect to `https://regimeapi.com/mcp` (zero-auth).

## Alpaca + RegimeAPI risk filter

```bash
python3 examples/alpaca_regime_filter.py
```

How it works:

1. Fetches `https://regimeapi.com/v1/brief` (no API key).
2. Uses the 0%-crypto `equity_regime` label by default, so BTC/ETH moves do not drive stock/ETF sizing. If `equity_regime` is missing it falls back to the cross-asset composite label in the brief, then to `/v1/composite`. If RegimeAPI cannot be reached at all, it defaults to `DEFENSIVE` (conservative sizing). Use `--prefer composite` to size off the cross-asset composite instead.
3. Maps the label to a position-size multiplier: `RISK_ON` 1.0x, `NEUTRAL` 0.5x, `DEFENSIVE` 0.25x (`--defensive-multiplier 0` for cash). Target allocation = `--base-allocation` x multiplier.
4. If the brief is older than `--max-age-hours` (default 96), a `RISK_ON` reading is capped at `NEUTRAL` sizing.
5. Compares the current position with the target and prints BUY / SELL / HOLD with the share count.

Modes:

- **Dry run (default):** no Alpaca keys needed. Uses a hypothetical account (`--equity`, default $100,000; `--price`, default $100).
- **Alpaca paper check:** set `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` to your Alpaca **paper** keys. The script reads paper account equity, the current position, and the latest IEX trade price, then prints the sizing check. It does not place orders.
- **Alpaca paper order:** add `--submit` to place one paper market order that moves the position toward the target. The script only talks to `https://paper-api.alpaca.markets`, never the live brokerage.

Useful options: `--symbol QQQ`, `--base-allocation 0.6`, `--prefer composite`, `--defensive-multiplier 0`, `--json`.

The multipliers are an illustrative sizing rule, not an optimized strategy. The lagged S&P 500 study (https://regimeapi.com/methodology/#sp500-study) describes historical volatility and drawdown by regime; it is not a return-prediction backtest.

Research signals from public data only; not investment advice.
