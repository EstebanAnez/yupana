"""Generate the synthetic SAP style tables for Kestrova Motors.

Run: uv run python -m data.gen [--as-of YYYY-MM-DD]

All dates are built as day offsets from the as_of date, so the planted stories (docs/SPEC.md
section 2) hold on whatever day the data is generated. `generate` is pure: the same date and seed
always give the same tables. The planted rows are returned separately, for tests only.
"""

import argparse
import json
import logging
import math
import zlib
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

import settings
from data import master

SEED = 42
RAW_DIR = Path(__file__).parent / "raw"
PLANT = "NL01"
HISTORY_DAYS = 730
YEAR = 365

# Story 2: four price steps on every part of the expiring battery contract, about 6 percent in all.
BATTERY_STEPS = [(-330, 1.0147), (-262, 1.0147), (-195, 1.0147), (-128, 1.0147)]
BATTERY_CONTRACT_ENDS = 45

# Story 4: one price level per fastener vendor, up to 35 percent above the cheapest.
FAST_FACTORS = [1.08, 1.00, 1.04, 1.12, 1.35, 1.16, 1.20, 1.25, 1.30]

# Story 5: the late sensor vendor by receipt period: (quoted lead time factor, late share, slip).
SENSOR_NORMAL = (1.00, 0.05, (3, 8))
SENSOR_SLIDING = (1.06, 0.15, (5, 14))
SENSOR_LATE = (1.26, 0.35, (9, 25))
RADAR_ORDERS = [(3, 40), (6, 36), (10, 44), (14, 38), (18, 42), (23, 35), (27, 40)]  # (day, units)
RADAR_COVERED_UNTIL = 6  # stock covers the orders up to this day
RADAR_STOCK = 91
HARNESS_ORDERS = (14, 23)  # these two also need the premium audio harness
HARNESS_STOCK = 10

# Story 6: the harness vendor's defect rate multiplies on recent receipts.
RECENT_DAYS = 90
DRIFT_FACTOR = 4.2

MAVERICK_LINES = 40  # story 7
PRICE_ERRORS, EARLY_RECEIPTS, MISSING_SCHEDULES = 12, 20, 25  # story 8


class Generator:
    def __init__(self, as_of: date, seed: int):
        self.as_of = as_of
        self.seed = seed
        self.lines: list[dict] = []

    def rng(self, name: str) -> np.random.Generator:
        """A separate stream per step, so changing one step does not reshuffle the others."""
        return np.random.default_rng([self.seed, zlib.crc32(name.encode())])

    # Dates are day offsets from as_of; negative is the past.
    def day(self, offset: int) -> date:
        return self.as_of + timedelta(days=int(offset))

    def workday(self, offset: float, forward: bool = True) -> int:
        offset = int(offset)
        weekday = self.day(offset).weekday()
        if weekday < 5:
            return offset
        return offset + (7 - weekday) if forward else offset - (weekday - 4)

    def order_day(self, offset: int, rng) -> int:
        """A PO date. Weekend picks move to a random day of that week, so Fridays do not pile up."""
        friday = self.workday(offset, forward=False)
        return friday if friday == offset else friday - int(rng.integers(0, 5))

    # ---------------------------------------------------------------- master data

    def build_master(self):
        rng = self.rng("master")
        self.vendors = {v.key: v for v in master.VENDORS}
        numbers = rng.choice(np.arange(100010, 100990), len(self.vendors), replace=False)
        self.lifnr = {key: str(n) for key, n in zip(self.vendors, numbers, strict=True)}
        self.buyer_of = {c: b for b, (_, cats) in master.BUYERS.items() for c in cats}

        rows = []
        self.base_price = {}
        self.by_category = defaultdict(list)
        self.matnr_of = {}

        def add(matnr, text, category, price, unit="EA"):
            rows.append((matnr, text, category, unit))
            self.base_price[matnr] = price
            self.matnr_of[text] = matnr

        for category, bases in master.MATERIALS.items():
            for name, price, variants in bases:
                for step, variant in enumerate(variants):
                    matnr = f"{category}-{len(self.by_category[category]) + 1:04d}"
                    level = price * (1 + 0.12 * step) * math.exp(rng.normal(0, 0.07))
                    unit = "L" if name == "Hydraulic oil" else "EA"
                    add(matnr, f"{name} {variant}", category, level, unit)
                    self.by_category[category].append(matnr)
        for i, (name, price) in enumerate(master.VEHICLES, 1):
            add(f"VEHC-{i:04d}", name, "VEHC", price)
        for i, (name, price, _) in enumerate(master.SUBASSEMBLIES, 1):
            add(f"SUBA-{i:04d}", name, "SUBA", price)
        self.mara = pd.DataFrame(rows, columns=["MATNR", "MAKTX", "MATKL", "MEINS"])
        self.radar = self.matnr_of[master.RADAR_PART]
        self.harness = self.matnr_of[master.HARNESS_PART]

    def assign_sources(self):
        """Decide which vendor sells which material, and at what price level."""
        rng = self.rng("sources")
        self.sells: dict[str, list[str]] = defaultdict(list)
        self.level: dict[tuple[str, str], float] = {}
        for category, materials in self.by_category.items():
            vendors = [v for v in master.VENDORS if v.category == category and v.key != "CAST_B"]
            if category == "FAST":
                for v, factor in zip(vendors, FAST_FACTORS, strict=True):
                    for m in materials:
                        if rng.random() < 0.8:
                            self.sells[v.key].append(m)
                            self.level[v.key, m] = factor
                continue
            pool = [m for m in materials if m not in (self.radar, self.harness)]
            pool = [pool[i] for i in rng.permutation(len(pool))]
            weights = np.array([v.spend_musd**0.5 for v in vendors])
            cuts = np.round(np.cumsum(weights) / weights.sum() * len(pool)).astype(int)
            start = 0
            for v, end in zip(vendors, cuts, strict=True):
                self.sells[v.key] = pool[start:end]
                start = end
            # Some parts without a contract have a second source at a slightly higher price.
            info_vendors = [v for v in vendors if v.cover == "info"]
            own = {v.key: list(self.sells[v.key]) for v in info_vendors}
            for v in info_vendors:
                others = [o for o in info_vendors if o is not v]
                for m in own[v.key]:
                    if others and rng.random() < 0.35:
                        other = others[int(rng.integers(len(others)))]
                        self.sells[other.key].append(m)
                        self.level[other.key, m] = float(rng.uniform(1.03, 1.14))
        self.sells["SENS_1"].append(self.radar)
        self.sells["HARN_1"].append(self.harness)
        self.sells["CAST_B"] = list(self.sells["CAST_A"])

    # ---------------------------------------------------------------- prices and agreements

    def price_path(self, key: str, first: float, rng) -> tuple[list, tuple | None]:
        """Price steps as (day, price) and the notice behind one of them as (index, announced)."""
        category = self.vendors[key].category
        buyer = self.buyer_of[category]

        def step(earliest, latest, low, high):
            return (int(rng.integers(earliest, latest)), first * rng.uniform(low, high))

        if key == master.EXPIRING_BATTERY:
            path = [(-9999, first)]
            for offset, factor in BATTERY_STEPS:
                path.append((offset, path[-1][1] * factor))
            return path, (3, 1.03)
        start = (-9999, first)
        if category == "FAST":
            return [start], None  # flat, so the price spread between vendors is the story
        if buyer == master.AVOIDANCE_BUYER:
            if category == "COMP" and rng.random() < 0.85:
                return [start, step(-300, -150, 1.01, 1.03)], (1, rng.uniform(1.10, 1.15))
            if rng.random() < 0.15:
                return [start, step(-300, -90, 0.98, 0.99)], None
        elif buyer in master.STAR_BUYERS:
            if rng.random() < 0.65:
                return [start, step(-400, -90, 0.93, 0.965)], None
        elif rng.random() < 0.12:
            return [start, step(-330, -60, 0.975, 0.99)], None
        elif rng.random() < 0.35:
            notice = (1, rng.uniform(1.035, 1.05)) if rng.random() < 0.4 else None
            return [start, step(-400, -100, 1.01, 1.03)], notice
        return [start], None

    def build_prices(self):
        """Prices only change in steps. Noise per line would look like savings."""
        rng = self.rng("prices")
        self.steps: dict[tuple[str, str], list[tuple[int, float]]] = {}
        events = []
        for key, materials in self.sells.items():
            category = self.vendors[key].category
            digits = 4 if category == "FAST" else 2
            for m in materials:
                if key == "CAST_B":  # the same supplier, so the same price list
                    self.steps[key, m] = self.steps["CAST_A", m]
                    continue
                first = self.base_price[m] * self.level.get((key, m), 1.0)
                path, notice = self.price_path(key, first, rng)
                path = [(offset, round(p, digits)) for offset, p in path]
                self.steps[key, m] = path
                if notice:
                    i, announced = notice
                    old, new = path[i - 1][1], path[i][1]
                    announced = round(max(old * announced, new), digits)
                    row = (self.lifnr[key], m, self.buyer_of[category], old, announced, new)
                    events.append((path[i][0], *row))
        self.price_events = pd.DataFrame(
            [
                (f"PE{i:04d}", vendor, m, buyer, self.day(offset), old, announced, new)
                for i, (offset, vendor, m, buyer, old, announced, new) in enumerate(
                    sorted(events), 1
                )
            ],
            columns=[
                "event_id",
                "LIFNR",
                "MATNR",
                "EKGRP",
                "notice_date",
                "old_price",
                "announced_price",
                "negotiated_price",
            ],
        )

    def price(self, key: str, matnr: str, offset: int) -> float:
        """The agreed price on a day. A step takes effect the day after its notice."""
        return [p for start, p in self.steps[key, matnr] if offset > start][-1]

    def build_agreements(self):
        rng = self.rng("agreements")
        self.contracts = {}
        self.info = {}
        info_rows = []
        for key, v in self.vendors.items():
            if v.cover == "contract" and key != "CAST_B":
                start, end = int(rng.integers(-1000, -520)), int(rng.integers(130, 700))
                if key == master.EXPIRING_BATTERY:
                    start, end = BATTERY_CONTRACT_ENDS - 730, BATTERY_CONTRACT_ENDS
                elif key == "PWR_3":
                    end = 71  # one smaller contract also ends within 90 days
                number = str(4600000001 + len(self.contracts))
                self.contracts[key] = {"EBELN": number, "start": start, "end": end}
            if v.cover == "none":
                continue
            for m in self.sells[key]:
                infnr = str(5300000001 + len(info_rows))
                valid_from = int(rng.integers(-1100, -740))
                valid_to = int(rng.integers(120, 900))
                if v.cover == "info" and rng.random() < 0.15:
                    valid_to = int(rng.integers(-240, -30))  # expired and never renewed
                self.info[key, m] = infnr
                dates = (self.day(valid_from), self.day(valid_to))
                info_rows.append((infnr, self.lifnr[key], m, self.price(key, m, 0), *dates))
        self.contracts["CAST_B"] = self.contracts["CAST_A"]
        self.eina_eine = pd.DataFrame(
            info_rows, columns=["INFNR", "LIFNR", "MATNR", "NETPR", "valid_from", "valid_to"]
        )

    # ---------------------------------------------------------------- PO lines

    def demand_weight(self, offsets: np.ndarray) -> np.ndarray:
        """Volume ramps up over two years, with quiet weeks in July and December."""
        ramp = 0.72 + 0.56 * (offsets + HISTORY_DAYS) / HISTORY_DAYS
        season = {3: 1.1, 7: 0.8, 10: 1.12, 12: 0.8}
        return ramp * np.array([season.get(self.day(o).month, 1.0) for o in offsets])

    def add_line(self, key, matnr, bedat, menge, price=None, **extra):
        contract = self.contracts.get(key)
        on_contract = contract is not None and contract["start"] <= bedat <= contract["end"]
        category = self.vendors[key].category
        self.lines.append(
            {
                "vendor": key,
                "MATNR": matnr,
                "MATKL": category,
                "EKGRP": self.buyer_of[category],
                "bedat": bedat,
                "MENGE": int(menge),
                "NETPR": price or self.price(key, matnr, bedat),
                "KONNR": contract["EBELN"] if on_contract else None,
                "INFNR": None if on_contract else self.info.get((key, matnr)),
                "eindt": None,
                "budat": None,
                "lot": None,
                "tag": None,
                **extra,
            }
        )

    def may_order(self, matnr: str, bedat: int) -> bool:
        """Keep recent random orders away from the two parts whose supply story 5 controls."""
        if matnr == self.radar:
            return bedat < -115
        return matnr != self.harness or bedat < -55

    @staticmethod
    def round_quantity(category: str, quantity: float) -> int:
        step = 100 if category == "FAST" else 10 if quantity >= 500 else 1
        return max(step, int(round(quantity / step)) * step)

    def build_lines(self):
        """Orders per vendor, scaled so the last 12 months hit the vendor's target spend."""
        days = np.arange(-HISTORY_DAYS + 1, 0)
        cumulative = np.cumsum(self.demand_weight(days))
        cumulative /= cumulative[-1]
        for key, v in self.vendors.items():
            rng = self.rng(f"lines {key}")
            sizes = []  # 1 to 4 parts per PO
            while sum(sizes) < v.lines:
                sizes.append(int(rng.choice([1, 2, 3, 4], p=[0.4, 0.3, 0.2, 0.1])))
            # Orders spread evenly along the demand curve, with jitter.
            spots = (np.arange(len(sizes)) + rng.random(len(sizes))) / len(sizes)
            dates = days[np.searchsorted(cumulative, spots)]
            weight = {m: rng.lognormal(0, 0.45) for m in self.sells[key]}
            spread = 0.9 if v.category == "FAST" else 0.35
            drafts = []  # (material, day, relative value)
            for bedat, size in zip(dates, sizes, strict=True):
                bedat = self.order_day(int(bedat), rng)
                options = [m for m in self.sells[key] if self.may_order(m, bedat)]
                for i in rng.choice(len(options), min(size, len(options)), replace=False):
                    value = weight[options[i]] * rng.lognormal(0, spread)
                    if options[i] == self.radar:
                        value *= 0.25
                    drafts.append((options[i], bedat, value))
            target = v.spend_musd * 1e6
            scale = target / sum(value for _, bedat, value in drafts if bedat > -YEAR)
            for _ in range(3):  # rounding to whole units moves the total, so correct for it
                rows = []
                for m, bedat, value in drafts:
                    quantity = value * scale / self.price(key, m, bedat)
                    rows.append((m, bedat, self.round_quantity(v.category, quantity)))
                scale *= target / sum(q * self.price(key, m, b) for m, b, q in rows if b > -YEAR)
            for row in rows:
                self.add_line(key, *row)

    def plant_maverick(self):
        """Story 7: parts under contract, bought off contract from a non preferred vendor."""
        rng = self.rng("maverick")
        pairs = []
        for category in ("HARN", "SEAT", "GLAS", "CAST", "TIRE", "PWR", "THRM"):
            sellers = [k for k, v in self.vendors.items() if v.category == category]
            outsider = next(k for k in sellers if not self.vendors[k].preferred)
            parts = [
                (k, m)
                for k in sellers
                if k in self.contracts and k != "CAST_B"
                for m in self.sells[k]
                if m != self.harness
            ]
            for i in rng.choice(len(parts), 2, replace=False):
                source, m = parts[i]
                contract_price = max(p for _, p in self.steps[source, m])
                price = round(contract_price * rng.uniform(1.08, 1.20), 2)
                usual = [x["MENGE"] for x in self.lines if (x["vendor"], x["MATNR"]) == (source, m)]
                pairs.append((outsider, m, price, float(np.median(usual)) if usual else 100.0))
        for i in range(MAVERICK_LINES):
            key, m, price, usual = pairs[i % len(pairs)]
            bedat = self.order_day(int(rng.integers(-340, -20)), rng)
            quantity = max(5, int(usual * rng.uniform(0.25, 0.6)))
            self.add_line(key, m, bedat, quantity, price, KONNR=None, INFNR=None, tag="maverick")

    # ---------------------------------------------------------------- production

    def build_bom(self, rng):
        usage = {"BATT": (4, 24), "FAST": (12, 60), "TIRE": (4, 4), "SENS": (1, 4), "HARN": (1, 2)}
        per_vehicle = {"SEAT": 3, "CAST": 3, "FAST": 4, "TIRE": 1}
        vehicle_categories = [c for c in self.by_category if c not in ("PACK", "MRO", "ITSW")]

        def pick(category, count):
            pool = [m for m in self.by_category[category] if m not in (self.radar, self.harness)]
            low, high = usage.get(category, (1, 1))
            chosen = rng.choice(len(pool), count, replace=False)
            return {pool[i]: int(rng.integers(low, high + 1)) for i in sorted(chosen)}

        self.bom = defaultdict(dict)
        for name, _ in master.VEHICLES:
            for category in vehicle_categories:
                self.bom[self.matnr_of[name]] |= pick(category, per_vehicle.get(category, 2))
        for name, _, categories in master.SUBASSEMBLIES:
            for category in categories:
                self.bom[self.matnr_of[name]] |= pick(category, 2 if category == "FAST" else 1)
        self.bom[self.matnr_of[master.RADAR_VEHICLE]][self.radar] = 1

    def build_production(self):
        rng = self.rng("production")
        self.build_bom(rng)
        radar_vehicle = self.matnr_of[master.RADAR_VEHICLE]
        orders = [
            {
                "MATNR": radar_vehicle,
                "start": self.workday(day),
                "PSMNG": units,
                "at_risk": day > RADAR_COVERED_UNTIL,
                "harness": day in HARNESS_ORDERS,
            }
            for day, units in RADAR_ORDERS
        ]
        vehicles = [self.matnr_of[name] for name, _ in master.VEHICLES]
        subassemblies = [self.matnr_of[name] for name, _, _ in master.SUBASSEMBLIES]
        for count, first, last in ((430, -YEAR, -1), (113, 1, 58)):
            for i in range(count):
                start = self.workday(first + (last - first) * (i + rng.random()) / count)
                is_vehicle = rng.random() < 0.55
                pool = vehicles if is_vehicle else subassemblies
                if 0 <= start <= 33:  # story 5 sets the radar vehicle's orders in this window
                    pool = [m for m in pool if m != radar_vehicle]
                m = pool[int(rng.integers(len(pool)))]
                units = int(rng.integers(5, 13)) * (5 if is_vehicle else 10)
                orders.append({"MATNR": m, "start": start, "PSMNG": units})

        orders.sort(key=lambda o: (o["start"], o["MATNR"], o["PSMNG"]))
        self.afko, self.resb, self.at_risk = [], [], []
        for i, o in enumerate(orders, 1):
            aufnr = str(1000000 + i)
            components = dict(self.bom[o["MATNR"]])
            if o.get("harness"):
                components[self.harness] = 1
            if o.get("at_risk"):
                self.at_risk.append((aufnr, o["harness"]))
            self.afko.append((aufnr, o["MATNR"], o["start"], o["PSMNG"]))
            for m, per_unit in components.items():
                self.resb.append((aufnr, m, per_unit * o["PSMNG"], o["start"]))

    def build_stock(self):
        """Stock covers the next 30 days for every part except the two story 5 parts. For about ten
        parts an open PO arrives in time instead, so good open POs are in the picture too."""
        rng = self.rng("stock")
        needs = defaultdict(list)
        for _, m, quantity, day in self.resb:
            if 0 <= day <= 30:
                needs[m].append((day, quantity))
        self.stock = {}
        for m, category in zip(self.mara["MATNR"], self.mara["MATKL"], strict=True):
            total = sum(q for _, q in needs[m])
            if category in ("VEHC", "SUBA"):
                self.stock[m] = int(rng.integers(0, 40))
            elif total:
                self.stock[m] = int(total * rng.uniform(1.1, 2.4)) + 1
            else:
                usual = math.log(max(20, 60000 / self.base_price[m]))
                self.stock[m] = int(rng.lognormal(usual, 0.5))

        self.covered_by_po = []
        vendors = "BATT_2 COMP_2 SEAT_1 SEAT_2 CAST_2 GLAS_1 THRM_1 TIRE_1 PWR_2 HARN_2"
        for key in vendors.split():
            for m in self.sells[key]:
                later = [d for d, _ in needs[m] if d >= 16]
                if not later or len(later) == len(needs[m]):
                    continue
                before = sum(q for d, q in needs[m] if d < min(later))
                total = sum(q for _, q in needs[m])
                self.stock[m] = int(before * 1.05) + 1
                eindt = self.workday(min(later) - 8, forward=False)
                bedat = self.workday(min(-2, eindt - self.vendors[key].lead), forward=False)
                self.add_line(key, m, bedat, math.ceil(total * 1.2), eindt=eindt, tag="cover")
                self.covered_by_po.append(m)
                break

        # Story 5: the radar POs land after the orders that need them. The first one looks fine by
        # its promised date and only misses once the vendor's usual delay is added.
        self.stock[self.radar] = RADAR_STOCK
        self.stock[self.harness] = HARNESS_STOCK
        last_need = self.workday(RADAR_ORDERS[-1][0])
        for eindt, quantity in ((last_need - 1, 200), (37, 260), (46, 240)):
            eindt = self.workday(eindt, forward=False)
            bedat = self.workday(eindt - 85, forward=False)
            self.add_line("SENS_1", self.radar, bedat, quantity, eindt=eindt, tag="radar")
        for eindt, bedat, quantity in ((33, -4, 320), (47, -1, 300)):
            eindt, bedat = self.workday(eindt), self.workday(bedat, forward=False)
            self.add_line("HARN_1", self.harness, bedat, quantity, eindt=eindt, tag="harness")

    # ---------------------------------------------------------------- deliveries

    @staticmethod
    def sensor_period(receipt: float) -> tuple:
        if receipt < -2 * RECENT_DAYS:
            return SENSOR_NORMAL
        return SENSOR_SLIDING if receipt < -RECENT_DAYS else SENSOR_LATE

    def build_deliveries(self):
        """Promised date, then receipt. Late lines follow a quota so small vendors do not look bad
        by chance; only the story 5 sensor vendor really slips."""
        self.lines.sort(key=lambda x: (x["bedat"], self.lifnr[x["vendor"]], x["MATNR"]))
        for key, v in self.vendors.items():
            rng = self.rng(f"deliveries {key}")
            lines = [x for x in self.lines if x["vendor"] == key]
            quota = rng.random()
            # Some vendors are steadier than others; the story 5 vendor's drift stays readable.
            spread = 0.05 if key == master.LATE_SENSOR else rng.uniform(0.03, 0.11)
            for line in lines:
                factor, share, slip = 1.0, v.late, (2, max(4, round(v.lead * 0.2)))
                if key == master.LATE_SENSOR:
                    factor, share, slip = self.sensor_period(line["bedat"] + v.lead)
                quoted = v.lead * factor * (1 + spread * np.clip(rng.normal(), -2.4, 2.4))
                if line["eindt"] is None:
                    line["eindt"] = self.workday(line["bedat"] + round(quoted))
                quota += share
                line["late"] = quota >= 1
                quota -= line["late"]
                line["slip"] = int(rng.integers(slip[0], slip[1] + 1))
                line["early"] = int(rng.integers(0, round(v.lead * 0.06) + 2))
                self.set_receipt(line)
            if key != master.LATE_SENSOR:
                self.calm_recent(lines)

    def set_receipt(self, line):
        if line["late"]:
            budat = self.workday(line["eindt"] + line["slip"])
        else:
            budat = self.workday(line["eindt"] - line["early"], forward=False)
        line["budat"] = budat if budat < 0 else None

    @staticmethod
    def is_late(line) -> bool:
        return line["budat"] > line["eindt"]

    def calm_recent(self, lines):
        """Keep normal vendors at 87 percent on time or better over the last 90 days."""
        while True:
            recent = [x for x in lines if (x["budat"] or -YEAR) >= -RECENT_DAYS - 5]
            late = [x for x in recent if self.is_late(x)]
            if len(late) <= 0.13 * len(recent):
                return
            late[0]["late"] = False
            self.set_receipt(late[0])

    def number_lines(self):
        """Lines of one vendor and day share a PO. POs are numbered in date order."""
        rng = self.rng("receipts")
        number, previous, item = 4500000000, None, 0
        for line in self.lines:
            header = (line["bedat"], line["vendor"])
            if header != previous:
                number, previous, item = number + 1, header, 0
            item += 10
            line["EBELN"], line["EBELP"] = str(number), item
            short = rng.random() < 0.03
            line["received"] = max(
                1, int(line["MENGE"] * (rng.uniform(0.85, 0.97) if short else 1))
            )

    # ---------------------------------------------------------------- quality

    def build_inspections(self):
        rng = self.rng("inspections")
        lots = []
        for line in self.lines:
            v = self.vendors[line["vendor"]]
            drifting = v.key == master.DRIFT_HARNESS
            if line["budat"] is None or not v.ppm or not (drifting or rng.random() < 0.3):
                continue
            rate = v.ppm / 1e6 * rng.uniform(0.8, 1.2)
            in_drift = drifting and line["budat"] >= -RECENT_DAYS
            rejected = int(rng.binomial(line["received"], rate * (DRIFT_FACTOR if in_drift else 1)))
            lots.append(
                {"line": line, "n": line["received"], "rejected": rejected, "in_drift": in_drift}
            )
        self.calm_defects(lots)
        lots.sort(key=lambda x: (x["line"]["budat"], x["line"]["EBELN"], x["line"]["EBELP"]))
        self.qals = []
        for i, lot in enumerate(lots, 1):
            line = lot["line"]
            line["lot"] = str(10000000 + i)
            verdict = "R" if lot["rejected"] / lot["n"] > 0.008 else "A"
            source = (line["EBELN"], line["EBELP"], self.lifnr[line["vendor"]], line["MATNR"])
            self.qals.append((line["lot"], *source, lot["n"], lot["rejected"], verdict))

    def calm_defects(self, lots):
        """With about 1,000 vendor months, some would cross a 3 sigma limit by chance. Trim those,
        so a flagged month means a real drift. The story 6 months are left alone."""
        by_vendor = defaultdict(list)
        for lot in lots:
            key = lot["line"]["vendor"]
            by_vendor["CAST_A" if key == "CAST_B" else key].append(lot)
        for vendor_lots in by_vendor.values():
            months = defaultdict(list)
            for lot in vendor_lots:
                day = self.day(lot["line"]["budat"])
                months[day.year, day.month].append(lot)
            normal = [m for m in months.values() if not any(x["in_drift"] for x in m)]
            changed = True
            while changed:
                changed = False
                share = sum(x["rejected"] for x in vendor_lots) / sum(x["n"] for x in vendor_lots)
                for month in normal:
                    n = sum(x["n"] for x in month)
                    limit = share + 3 * math.sqrt(share * (1 - share) / n)
                    if sum(x["rejected"] for x in month) / n > limit * 0.98:
                        max(month, key=lambda x: x["rejected"])["rejected"] -= 1
                        changed = True

    # ---------------------------------------------------------------- story 8

    def plant_dirty_data(self):
        """Break a few ordinary lines, one error each, and leave every other story alone.
        The duplicate vendor (8a) is already in the vendor list."""
        rng = self.rng("dirty")

        def spoil(lines, count, tag):
            chosen = [lines[i] for i in sorted(rng.choice(len(lines), count, replace=False))]
            for line in chosen:
                line["tag"] = tag
            return chosen

        # (b) keyed per 100 with PEINH left at 1: small fastener lines, at most one per part.
        year = [x for x in self.lines if x["MATKL"] == "FAST" and -350 < x["bedat"] < -5]
        year.sort(key=lambda x: x["MENGE"] * x["NETPR"])
        small = {}
        for line in year[: len(year) // 2]:
            if sum(x["MATNR"] == line["MATNR"] for x in year) >= 6:
                small.setdefault(line["MATNR"], line)
        for line in spoil(list(small.values()), PRICE_ERRORS, "price_unit_error"):
            line["NETPR"] = round(line["NETPR"] * 100, 4)

        story_vendors = {*master.CONTRACT_GAP, master.EXPIRING_BATTERY, master.DRIFT_HARNESS}

        def ordinary(received):
            return [
                x
                for x in self.lines
                if x["tag"] is None
                and x["lot"] is None
                and x["vendor"] not in story_vendors
                and x["MATNR"] not in self.covered_by_po
                and (x["bedat"] > -420 and x["budat"] if received else not x["budat"])
            ]

        # (c) goods receipt dated before the PO.
        for line in spoil(ordinary(received=True), EARLY_RECEIPTS, "gr_before_po"):
            early = line["bedat"] - int(rng.integers(3, 28))
            line["budat"] = self.workday(early, forward=False)
        # (d) no schedule line: mostly received lines, a few still open.
        spoil(ordinary(received=True), MISSING_SCHEDULES - 4, "missing_schedule_line")
        still_open = [x for x in ordinary(received=False) if x["eindt"] > 0]
        spoil(still_open, 4, "missing_schedule_line")

    # ---------------------------------------------------------------- output

    def purchasing_tables(self) -> tuple[pd.DataFrame, pd.DataFrame]:
        """EKKO and EKPO hold both POs (BSTYP F) and contracts (BSTYP K), as in SAP."""
        headers = {}
        items = []
        yearly = defaultdict(int)
        for x in self.lines:
            lifnr = self.lifnr[x["vendor"]]
            header = ("F", lifnr, x["EKGRP"], self.day(x["bedat"]), "USD", None, None)
            headers[x["EBELN"]] = header
            item = [x[c] for c in ("EBELN", "EBELP", "MATNR", "MATKL", "MENGE", "NETPR")]
            items.append((*item, 1, x["KONNR"], x["INFNR"]))
            if x["bedat"] > -YEAR:
                yearly[x["KONNR"], x["MATNR"]] += x["MENGE"]
        for key, c in self.contracts.items():
            if key == "CAST_B":
                continue
            category = self.vendors[key].category
            signed = self.day(self.workday(c["start"] - 14, forward=False))
            dates = (signed, "USD", self.day(c["start"]), self.day(c["end"]))
            headers[c["EBELN"]] = ("K", self.lifnr[key], self.buyer_of[category], *dates)
            for i, m in enumerate(self.sells[key], 1):
                target = yearly[c["EBELN"], m] * (c["end"] - c["start"]) / YEAR
                quantity = max(100, int(round(target, -2)))
                price = self.price(key, m, 0)
                items.append((c["EBELN"], i * 10, m, category, quantity, price, 1, None, None))
        ekko = pd.DataFrame(
            [(ebeln, *header) for ebeln, header in sorted(headers.items())],
            columns=["EBELN", "BSTYP", "LIFNR", "EKGRP", "BEDAT", "WAERS", "KDATB", "KDATE"],
        )
        ekpo = pd.DataFrame(
            sorted(items, key=lambda x: x[:2]),
            columns="EBELN EBELP MATNR MATKL MENGE NETPR PEINH KONNR INFNR".split(),
        )
        return ekko, ekpo

    def standard_cost(self) -> pd.DataFrame:
        rng = self.rng("standard cost")
        years = range(self.day(-HISTORY_DAYS - 7).year, self.day(62).year + 1)
        rows = []
        for m, category in zip(self.mara["MATNR"], self.mara["MATKL"], strict=True):
            is_fastener = category == "FAST"
            level = self.base_price[m] * (np.mean(FAST_FACTORS) if is_fastener else 1.0)
            for i, year in enumerate(years):
                price = level * (1 + 0.008 * i) * rng.uniform(0.985, 1.025)
                rows.append((m, year, round(float(price), 4 if is_fastener else 2)))
        return pd.DataFrame(rows, columns=["MATNR", "year", "std_price"])

    def tables(self) -> dict[str, pd.DataFrame]:
        ekko, ekpo = self.purchasing_tables()
        vendors = [
            (self.lifnr[k], v.name, v.country, v.city, v.preferred) for k, v in self.vendors.items()
        ]
        schedule = [
            (x["EBELN"], x["EBELP"], 1, self.day(x["eindt"]), x["MENGE"])
            for x in self.lines
            if x["tag"] != "missing_schedule_line"
        ]
        receipts = [
            (x["EBELN"], x["EBELP"], "1", self.day(x["budat"]), x["received"])
            for x in self.lines
            if x["budat"]
        ]
        rows = {
            "LFA1": (sorted(vendors), "LIFNR NAME1 LAND1 ORT01 preferred_flag"),
            "T024": ([(b, name) for b, (name, _) in master.BUYERS.items()], "EKGRP EKNAM"),
            "T023T": (list(master.CATEGORY_NAMES.items()), "MATKL WGBEZ"),
            "EKET": (schedule, "EBELN EBELP ETENR EINDT MENGE"),
            "EKBE": (receipts, "EBELN EBELP VGABE BUDAT MENGE"),
            "MARD": ([(m, PLANT, q) for m, q in self.stock.items()], "MATNR WERKS LABST"),
            "AFKO": (
                [(a, m, self.day(start), q) for a, m, start, q in self.afko],
                "AUFNR MATNR GSTRP PSMNG",
            ),
            "RESB": (
                [(a, m, q, self.day(d)) for a, m, q, d in self.resb],
                "AUFNR MATNR BDMNG BDTER",
            ),
            "QALS": (self.qals, "PRUEFLOS EBELN EBELP LIFNR MATNR LOSMENGE rejected_qty VCODE"),
        }
        return {
            **{name: pd.DataFrame(data, columns=c.split()) for name, (data, c) in rows.items()},
            "MARA": self.mara,
            "EKKO": ekko,
            "EKPO": ekpo,
            "EINA_EINE": self.eina_eine,
            "STD_COST": self.standard_cost(),
            "PRICE_EVENTS": self.price_events,
        }

    def answer_key(self) -> dict:
        def tagged(tag):
            return [[x["EBELN"], x["EBELP"]] for x in self.lines if x["tag"] == tag]

        lifnr = self.lifnr
        return {
            "contract_gap": sorted(lifnr[k] for k in master.CONTRACT_GAP),
            "expiring_battery": lifnr[master.EXPIRING_BATTERY],
            "star_buyers": list(master.STAR_BUYERS),
            "avoidance_buyer": master.AVOIDANCE_BUYER,
            "fast_vendors": sorted(lifnr[v.key] for v in master.VENDORS if v.category == "FAST"),
            "late_sensor": lifnr[master.LATE_SENSOR],
            "drift_harness": lifnr[master.DRIFT_HARNESS],
            "radar_part": self.radar,
            "harness_part": self.harness,
            "at_risk_orders": [aufnr for aufnr, _ in self.at_risk],
            "harness_orders": [aufnr for aufnr, harness in self.at_risk if harness],
            "covered_by_open_po": sorted(self.covered_by_po),
            "maverick_lines": tagged("maverick"),
            "duplicate_vendor": sorted(lifnr[k] for k in master.DUPLICATE),
            "golden_vendor": lifnr[master.DUPLICATE[0]],
            "price_unit_error": tagged("price_unit_error"),
            "gr_before_po": tagged("gr_before_po"),
            "missing_schedule_line": tagged("missing_schedule_line"),
        }


def generate(as_of: date, seed: int = SEED) -> tuple[dict[str, pd.DataFrame], dict]:
    """Return (tables by SAP name, planted rows by story)."""
    g = Generator(as_of, seed)
    g.build_master()
    g.assign_sources()
    g.build_prices()
    g.build_agreements()
    g.build_lines()
    g.plant_maverick()
    g.build_production()
    g.build_stock()
    g.build_deliveries()
    g.number_lines()
    g.build_inspections()
    g.plant_dirty_data()
    return g.tables(), g.answer_key()


def write(as_of: date, out_dir: Path = RAW_DIR, seed: int = SEED) -> dict[str, pd.DataFrame]:
    tables, planted = generate(as_of, seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_parquet(out_dir / f"{name}.parquet", index=False)
    meta = pd.DataFrame({"as_of": [as_of], "seed": [seed]})
    meta.to_parquet(out_dir / "_meta.parquet", index=False)
    (out_dir / "_planted.json").write_text(json.dumps(planted, indent=2), encoding="utf-8")
    return tables


log = logging.getLogger(__name__)
DEMO_AS_OF = date(2026, 12, 20)  # the README numbers and the evaluation belong to this date


def default_as_of() -> date:
    """YUPANA_AS_OF from the app's secrets or the environment (.env included), or else the demo
    date, so a deploy with no setting shows the same numbers as the README."""
    pinned = settings.get("YUPANA_AS_OF")
    if not pinned:
        return DEMO_AS_OF
    try:
        return date.fromisoformat(pinned)
    except ValueError:  # a typo in a setting must not stop the app
        log.warning("YUPANA_AS_OF=%r is not a date like 2026-12-20; using %s.", pinned, DEMO_AS_OF)
        return DEMO_AS_OF


def main():
    parser = argparse.ArgumentParser(description="Generate the Kestrova Motors SAP tables.")
    parser.add_argument("--as-of", type=date.fromisoformat, default=default_as_of())
    args = parser.parse_args()
    tables = write(args.as_of)
    print(f"Wrote {len(tables)} tables to {RAW_DIR} as of {args.as_of}")
    for name, table in tables.items():
        print(f"  {name:<13}{len(table):>7,} rows")


if __name__ == "__main__":
    main()
