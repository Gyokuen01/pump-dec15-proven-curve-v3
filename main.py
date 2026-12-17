#!/usr/bin/env python3
"""Sextant v3: proven-curve probe, one confirming ramp, patient winners.

A coin earns a probe only after its bonding curve already holds real
demand: 25-40 SOL of real reserve, price at least 70% above creation,
trading near its high, and no single buyer supplying over a fifth of
buy flow.  The probe uses the full 100 bps order cap.  Flat ramps of
the same capped size follow only while the position itself keeps
proving out: the first at +10% over average cost, then one more for
each further 20 points of gain, at most six.  Adds are gated on the
position's own profit, never on raw momentum, so a rug gets no adds.

Exits are asymmetric: cut at -15%, recycle stale positions after 700
slots unless they have doubled, take profit at +200%, and trail 35%
below the peak once a position has been up 50%.  Standard library
only, deterministic, no clock, no randomness, no network.
"""
import json
import sys

SOL = 1_000_000_000
RESERVE_LO = 25.0
RESERVE_HI = 40.0
RISE = 1.7
NEAR_HIGH = 0.95
BUYER_CAP = 0.20
MIN_BUYERS = 5
MIN_BUY_FLOW = 5.0
PROBE = 0.40
PROBE_BPS = 100
RAMP = 0.35
RAMP_BPS = 200
RAMP_TRIGGER = 0.10
RAMP_STEP = 0.20
RAMP_MAX = 6
STOP_LOSS = -0.15
TAKE_PROFIT = 2.0
TRAIL_ARM = 0.50
TRAIL_DROP = 0.35
STALE_AFTER = 700
STALE_GAIN = 1.0
MAX_OPEN = 24
MAX_BATCH_ORDERS = 8
KEEP_CASH = 0.20
SLIPPAGE = 3000


class Curve:
    __slots__ = ("born", "now", "peak_price", "reserve", "buyers",
                 "bought", "sold", "tried", "busy", "leaving",
                 "entered", "best", "ramped")

    def __init__(self):
        self.born = 0.0
        self.now = 0.0
        self.peak_price = 0.0
        self.reserve = 0.0
        self.buyers = {}
        self.bought = 0.0
        self.sold = 0.0
        self.tried = False
        self.busy = False
        self.leaving = False
        self.entered = -1
        self.best = 0.0
        self.ramped = 0


def spot(quote_reserve, token_reserve):
    return quote_reserve / token_reserve if token_reserve > 0 else 0.0


def proven(curve):
    if curve.tried or curve.busy or curve.born <= 0 or curve.now <= 0:
        return False
    if not RESERVE_LO <= curve.reserve <= RESERVE_HI:
        return False
    if curve.now < curve.born * RISE:
        return False
    if curve.now < curve.peak_price * NEAR_HIGH:
        return False
    if len(curve.buyers) < MIN_BUYERS or curve.bought < MIN_BUY_FLOW:
        return False
    biggest = max(curve.buyers.values()) if curve.buyers else curve.bought
    return curve.bought > 0 and biggest / curve.bought <= BUYER_CAP


def run():
    curves = {}
    sequence = 0
    cash = 10 * SOL
    open_cap = MAX_OPEN
    batch_cap = MAX_BATCH_ORDERS
    reserve_bps_cap = 10000

    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        message = json.loads(raw)
        kind = message.get("type")
        if kind == "hello":
            cash = int(message["capital"]["lamports"])
            caps = message.get("caps", {})
            open_cap = min(MAX_OPEN, int(caps.get("max_open_positions", MAX_OPEN)))
            batch_cap = min(MAX_BATCH_ORDERS,
                            int(caps.get("max_orders_per_batch", MAX_BATCH_ORDERS)))
            reserve_bps_cap = int(caps.get("max_order_bps_of_real_reserve", 10000))
            continue
        if kind == "done":
            break
        if kind != "batch":
            continue

        slot = int(message["slot"])
        for event in message.get("events", []):
            mint = event.get("mint")
            if not mint:
                continue
            curve = curves.setdefault(mint, Curve())
            what = event.get("event")
            if what == "CreateEvent":
                born = spot(int(event["virtual_sol_reserves"]),
                            int(event["virtual_token_reserves"]))
                if born > 0:
                    curve.born = born
                    curve.now = born
                    curve.peak_price = max(curve.peak_price, born)
            elif what == "TradeEvent":
                here = spot(int(event["virtual_sol_reserves"]),
                            int(event["virtual_token_reserves"]))
                if curve.born <= 0 and here > 0:
                    curve.born = here
                if here > 0:
                    curve.now = here
                    curve.peak_price = max(curve.peak_price, here)
                curve.reserve = int(event["real_sol_reserves"]) / SOL
                amount = int(event["sol_amount"]) / SOL
                if event.get("is_buy"):
                    who = event.get("user", "")
                    curve.buyers[who] = curve.buyers.get(who, 0.0) + amount
                    curve.bought += amount
                else:
                    curve.sold += amount
            elif what == "CompleteEvent":
                curve.tried = True

        for mark in message.get("marks", []):
            curve = curves.get(mark.get("mint"))
            if curve is None:
                continue
            here = spot(int(mark["virtual_quote_reserves"]),
                        int(mark["virtual_token_reserves"]))
            if here > 0:
                curve.now = here
                curve.peak_price = max(curve.peak_price, here)
            curve.reserve = int(mark["real_quote_reserves"]) / SOL

        account = message.get("account", {})
        cash = int(account.get("cash_lamports", cash))
        held = {p["mint"]: p for p in account.get("positions", [])}

        for fill in message.get("fills", []):
            curve = curves.get(fill.get("mint"))
            if curve is None:
                continue
            curve.busy = False
            filled = fill.get("status") in ("filled", "partial")
            if fill.get("side") == "sell":
                curve.leaving = False
                if filled:
                    curve.tried = True
                    curve.entered = -1
                    curve.best = 0.0
                    curve.ramped = 0
            elif fill.get("side") == "buy" and filled and curve.entered < 0:
                curve.entered = slot
                curve.best = curve.now

        orders = []

        def queue(order):
            if len(orders) >= batch_cap:
                return False
            orders.append(order)
            return True

        def position_gain(curve, position):
            tokens = int(position["token_amount"])
            cost = int(position["cost_lamports"])
            if tokens <= 0 or cost <= 0 or curve.now <= 0:
                return None
            return curve.now / (cost / tokens) - 1.0

        # Exits before entries, so cash and slots recycle in one batch.
        for mint in sorted(held):
            curve = curves.get(mint)
            if curve is None or curve.leaving:
                continue
            gain = position_gain(curve, held[mint])
            if gain is None:
                continue
            if curve.entered < 0:
                curve.entered = slot
            curve.best = max(curve.best, curve.now)
            average = int(held[mint]["cost_lamports"]) / int(held[mint]["token_amount"])
            peak_gain = curve.best / average - 1.0 if average > 0 else 0.0
            stale = slot - curve.entered >= STALE_AFTER and gain < STALE_GAIN
            trailed = peak_gain >= TRAIL_ARM and curve.now <= curve.best * (1.0 - TRAIL_DROP)
            if gain <= STOP_LOSS or gain >= TAKE_PROFIT or trailed or stale:
                sequence += 1
                if queue({"side": "sell", "client_id": "exit-%d" % sequence,
                          "mint": mint,
                          "token_amount": str(int(held[mint]["token_amount"])),
                          "max_slippage_bps": SLIPPAGE}):
                    curve.leaving = True
                    curve.busy = True

        # Confirming ramps, each gated on the position's own gain.
        for mint in sorted(held):
            if len(orders) >= batch_cap:
                break
            curve = curves.get(mint)
            if curve is None or curve.ramped >= RAMP_MAX or curve.busy or curve.leaving:
                continue
            gain = position_gain(curve, held[mint])
            if gain is None or gain < RAMP_TRIGGER + curve.ramped * RAMP_STEP:
                continue
            ceiling = curve.reserve * min(RAMP_BPS, reserve_bps_cap) / 10000.0
            size = min(RAMP, ceiling, cash / SOL - KEEP_CASH)
            if size < 0.01:
                continue
            sequence += 1
            if queue({"side": "buy", "client_id": "ramp-%d" % sequence,
                      "mint": mint, "quote_lamports": str(int(size * SOL)),
                      "max_slippage_bps": SLIPPAGE}):
                curve.ramped += 1
                curve.busy = True
                cash -= int(size * SOL)

        # Fresh probes on the strongest proven curves first.
        if len(held) < open_cap:
            ranked = []
            for mint, curve in curves.items():
                if mint not in held and proven(curve):
                    ranked.append((-(curve.now / curve.born), -curve.reserve, mint))
            ranked.sort()
            for _, _, mint in ranked[:open_cap - len(held)]:
                if len(orders) >= batch_cap:
                    break
                curve = curves[mint]
                ceiling = curve.reserve * min(PROBE_BPS, reserve_bps_cap) / 10000.0
                size = min(PROBE, ceiling, cash / SOL - KEEP_CASH)
                if size < 0.01:
                    continue
                sequence += 1
                if queue({"side": "buy", "client_id": "probe-%d" % sequence,
                          "mint": mint, "quote_lamports": str(int(size * SOL)),
                          "max_slippage_bps": SLIPPAGE}):
                    curve.busy = True
                    curve.tried = True
                    cash -= int(size * SOL)

        sys.stdout.write(json.dumps(
            {"type": "reply", "seq": message["seq"], "orders": orders},
            separators=(",", ":")) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    run()
