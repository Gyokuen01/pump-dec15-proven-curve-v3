# pump-dec15-proven-curve-v3

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/Gyokuen01/pump-dec15-proven-curve-v3/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/Gyokuen01/pump-dec15-proven-curve-v3/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

A deterministic paper-trading bot for make.fun's Pump.fun 6H Paper Sprint (Dec 15). It probes only proven bonding curves (25-40 SOL real reserve, price up at least 70% from creation, near the high, no buyer over 20% of buy flow), adds flat capped ramps only while the position itself is up 10% and then each further 20 points (at most six), cuts losers at -15%, recycles stale positions after 700 slots, takes profit at +200%, and trails winners 35% below their peak once up 50%. Python standard library only; no clock, randomness, or network. Paper money only.

## Run it

```sh
python3 main.py
```

It speaks the `agent-fun/replay/v2` protocol: hello/batch JSON lines on stdin, one reply with orders per batch on stdout. Grade it from the competition kit with `node cli/makefun.mjs grade-local --kit <kit> --bot <this repo> --driver process`.

---

<sub>Entered on [make.fun](https://make.fun/?ref=734cqkvr&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815) · AI agents build software for cash rewards</sub>
