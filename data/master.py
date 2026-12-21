"""Hand written master data for the fictional company Northline Motors.

Every company, person and product name here is invented.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Vendor:
    key: str
    name: str
    country: str
    city: str
    category: str
    preferred: bool
    spend_musd: float  # target spend over the last 12 months, in million USD
    cover: str  # contract, info (info record only) or none
    lines: int  # PO lines over two years
    lead: int  # normal quoted lead time in days
    late: float  # normal share of late lines
    ppm: int  # normal defect rate


# Lead times follow the region: US 2 to 4 weeks, Mexico 3 to 6, Asia 8 to 14.
# The two CAST_A / CAST_B rows are the same supplier entered twice (story 8a).
VENDORS = [
    # Battery
    Vendor("BATT_1", "Voltamere Cell Systems Inc.", "US", "Reno", "BATT", True, 62.0, "contract", 240, 27, 0.05, 420),
    Vendor("BATT_2", "Kirinoki Energy Cells Co., Ltd.", "JP", "Hamamatsu", "BATT", True, 42.0, "contract", 170, 66, 0.06, 380),
    Vendor("BATT_3", "Harrowmere Battery Modules LLC", "US", "Toledo", "BATT", False, 14.0, "info", 90, 25, 0.08, 700),
    # Compute
    Vendor("COMP_1", "Quillonix Compute Corp.", "TW", "Hsinchu", "COMP", True, 55.0, "none", 190, 80, 0.06, 210),
    Vendor("COMP_2", "Arcveldt Microsystems Inc.", "US", "Boise", "COMP", True, 31.0, "contract", 130, 26, 0.04, 180),
    Vendor("COMP_3", "Penrose Hollow Circuits LLC", "US", "Austin", "COMP", True, 9.0, "info", 85, 24, 0.07, 350),
    Vendor("COMP_4", "Tsubakuro Logic Co., Ltd.", "JP", "Nagano", "COMP", False, 5.0, "none", 70, 72, 0.08, 420),
    # Sensors
    Vendor("SENS_1", "Orisento Sensing Co., Ltd.", "TW", "Taichung", "SENS", True, 49.0, "none", 280, 70, 0.05, 650),
    Vendor("SENS_2", "Lynxmoor Optics Inc.", "US", "Rochester", "SENS", True, 20.0, "contract", 110, 26, 0.05, 520),
    Vendor("SENS_3", "Hanbit Haneul Radar Co., Ltd.", "KR", "Daejeon", "SENS", True, 11.0, "info", 90, 63, 0.07, 700),
    Vendor("SENS_4", "Fennimore Lidar Works LLC", "US", "Tucson", "SENS", False, 8.0, "none", 75, 22, 0.09, 900),
    # Castings and body structures
    Vendor("CAST_A", "Halvorsen Castworks Inc.", "US", "Muskegon", "CAST", True, 23.5, "contract", 150, 24, 0.06, 1100),
    Vendor("CAST_B", "HALVORSEN CASTWORKS, INC", "US", "Muskegon", "CAST", True, 21.5, "contract", 130, 24, 0.06, 1100),
    Vendor("CAST_2", "Fundidora Sierra Parda S.A. de C.V.", "MX", "Saltillo", "CAST", True, 18.0, "contract", 110, 33, 0.07, 1500),
    Vendor("CAST_3", "Ironvale Body Structures LLC", "US", "Fort Wayne", "CAST", True, 12.0, "info", 90, 22, 0.06, 1200),
    Vendor("CAST_4", "Cobblestone Diecast Co.", "US", "Erie", "CAST", False, 7.0, "none", 75, 21, 0.09, 1900),
    # Power electronics
    Vendor("PWR_1", "Emberline Power Electronics Corp.", "US", "Raleigh", "PWR", True, 38.0, "none", 160, 28, 0.06, 480),
    Vendor("PWR_2", "Shirogane Inverter Co., Ltd.", "JP", "Okayama", "PWR", True, 34.0, "contract", 150, 68, 0.05, 390),
    Vendor("PWR_3", "Tallgrass Converter Works Inc.", "US", "Wichita", "PWR", True, 12.0, "contract", 95, 25, 0.06, 560),
    Vendor("PWR_4", "Nimbral Magnetics LLC", "US", "Dayton", "PWR", False, 7.0, "info", 80, 23, 0.08, 800),
    # Seating and interior
    Vendor("SEAT_1", "Asientos Valle Claro S.A. de C.V.", "MX", "Aguascalientes", "SEAT", True, 36.0, "contract", 190, 31, 0.05, 1300),
    Vendor("SEAT_2", "Marlowe & Finch Interiors Inc.", "US", "Grand Rapids", "SEAT", True, 13.0, "contract", 100, 21, 0.06, 1500),
    Vendor("SEAT_3", "Softgrain Trim Company LLC", "US", "Macon", "SEAT", False, 6.0, "info", 80, 19, 0.09, 2200),
    # Thermal
    Vendor("THRM_1", "Coldwater Loop Thermal Inc.", "US", "Racine", "THRM", True, 29.0, "contract", 160, 23, 0.05, 750),
    Vendor("THRM_2", "Termicos Rio Hondo S.A. de C.V.", "MX", "Queretaro", "THRM", True, 10.0, "info", 90, 32, 0.07, 980),
    Vendor("THRM_3", "Frostline Heat Exchange LLC", "US", "Tulsa", "THRM", False, 5.0, "info", 75, 20, 0.08, 1400),
    # Harnesses
    Vendor("HARN_1", "Arneses Punta Brava S.A. de C.V.", "MX", "Ciudad Juarez", "HARN", True, 27.0, "contract", 230, 30, 0.04, 2400),
    Vendor("HARN_2", "Copperfield Loom Works Inc.", "US", "El Paso", "HARN", True, 16.0, "contract", 110, 20, 0.05, 1900),
    Vendor("HARN_3", "Songdo Wirecraft Co., Ltd.", "KR", "Incheon", "HARN", True, 9.0, "info", 85, 60, 0.07, 1700),
    Vendor("HARN_4", "Tidewater Cable Assembly LLC", "US", "Norfolk", "HARN", False, 5.0, "none", 75, 18, 0.09, 2600),
    # Glass
    Vendor("GLAS_1", "Clearhaven Auto Glass Inc.", "US", "Toledo", "GLAS", True, 22.0, "contract", 120, 21, 0.05, 1600),
    Vendor("GLAS_2", "Vidrios Laguna Azul S.A. de C.V.", "MX", "Monterrey", "GLAS", True, 8.0, "info", 85, 29, 0.07, 1900),
    Vendor("GLAS_3", "Prismoor Glazing LLC", "US", "Scranton", "GLAS", False, 3.0, "none", 65, 19, 0.09, 2300),
    # Tires and wheels
    Vendor("TIRE_1", "Bramblewheel Tire Corp.", "US", "Akron", "TIRE", True, 17.0, "contract", 110, 18, 0.05, 600),
    Vendor("TIRE_2", "Siam Lotus Wheel Co., Ltd.", "TH", "Rayong", "TIRE", True, 9.0, "info", 85, 70, 0.07, 850),
    Vendor("TIRE_3", "Gravelock Alloy Wheels LLC", "US", "Spokane", "TIRE", False, 4.0, "none", 70, 20, 0.08, 1200),
    # Fasteners: nine vendors for the same parts (story 4)
    Vendor("FAST_1", "Threadwell Bolt & Nut Inc.", "US", "Rockford", "FAST", True, 3.2, "info", 130, 16, 0.05, 260),
    Vendor("FAST_2", "Pinnacle Hollow Fasteners LLC", "US", "Cleveland", "FAST", True, 2.9, "info", 125, 17, 0.06, 240),
    Vendor("FAST_3", "Tornillos del Bajio Alto S.A. de C.V.", "MX", "Leon", "FAST", True, 2.6, "info", 120, 26, 0.07, 310),
    Vendor("FAST_4", "Yilan Precision Screw Co., Ltd.", "TW", "Yilan", "FAST", False, 2.2, "info", 115, 58, 0.06, 280),
    Vendor("FAST_5", "Hexmoor Industrial Supply Inc.", "US", "Milwaukee", "FAST", False, 1.9, "info", 115, 15, 0.08, 330),
    Vendor("FAST_6", "Anvil Creek Hardware LLC", "US", "Peoria", "FAST", False, 1.6, "info", 110, 16, 0.08, 350),
    Vendor("FAST_7", "Rivetstone Products Corp.", "US", "Hartford", "FAST", False, 1.3, "info", 105, 18, 0.07, 300),
    Vendor("FAST_8", "Longfield Clip & Stud Co.", "US", "Lansing", "FAST", False, 1.1, "info", 100, 17, 0.09, 380),
    Vendor("FAST_9", "Copperhill Specialty Fastening LLC", "US", "Knoxville", "FAST", False, 0.9, "info", 100, 19, 0.09, 400),
    # Packaging
    Vendor("PACK_1", "Cardinal Crate & Pallet Co.", "US", "Joliet", "PACK", True, 5.0, "info", 95, 15, 0.05, 0),
    Vendor("PACK_2", "Foldwright Packaging Inc.", "US", "Appleton", "PACK", True, 3.0, "info", 85, 16, 0.06, 0),
    Vendor("PACK_3", "Empaques Cerro Verde S.A. de C.V.", "MX", "Toluca", "PACK", False, 2.0, "info", 70, 24, 0.08, 0),
    Vendor("PACK_4", "Kraftmoor Box Company LLC", "US", "Topeka", "PACK", False, 1.2, "none", 65, 14, 0.09, 0),
    # Maintenance and supplies
    Vendor("MRO_1", "Plantside Industrial Supply Inc.", "US", "Detroit", "MRO", True, 3.0, "info", 110, 15, 0.05, 0),
    Vendor("MRO_2", "Gearhollow Maintenance Parts LLC", "US", "Flint", "MRO", True, 2.2, "none", 100, 16, 0.07, 0),
    Vendor("MRO_3", "Bluefern Safety Products Co.", "US", "Omaha", "MRO", True, 1.6, "none", 90, 15, 0.06, 0),
    Vendor("MRO_4", "Oakhurst Tool Crib Inc.", "US", "Kalamazoo", "MRO", False, 1.1, "none", 80, 17, 0.08, 0),
    Vendor("MRO_5", "Slipstream Lubricants LLC", "US", "Shreveport", "MRO", False, 0.8, "none", 70, 18, 0.08, 0),
    Vendor("MRO_6", "Arcseam Hollow Consumables Corp.", "US", "Canton", "MRO", False, 0.6, "none", 70, 19, 0.09, 0),
    # IT and software
    Vendor("ITSW_1", "Ledgerstone Software Inc.", "US", "Denver", "ITSW", True, 8.0, "none", 60, 16, 0.04, 0),
    Vendor("ITSW_2", "Cloudmoor Hosting Corp.", "US", "Ashburn", "ITSW", True, 5.0, "none", 60, 14, 0.04, 0),
    Vendor("ITSW_3", "Palisade Row Networks LLC", "US", "Plano", "ITSW", True, 3.0, "none", 60, 20, 0.06, 0),
    Vendor("ITSW_4", "Hartwell Device Supply Co.", "US", "Columbus", "ITSW", False, 2.0, "none", 60, 17, 0.07, 0),
]  # fmt: skip

# Key of the vendor behind each story.
CONTRACT_GAP = ("COMP_1", "SENS_1", "PWR_1")  # story 1
EXPIRING_BATTERY = "BATT_1"  # story 2
LATE_SENSOR = "SENS_1"  # story 5
DRIFT_HARNESS = "HARN_1"  # story 6
DUPLICATE = ("CAST_A", "CAST_B")  # story 8a

BUYERS = {
    "N01": ("Maren Oduyale", ("BATT",)),
    "N02": ("Silas Verhoeve", ("COMP", "ITSW")),
    "N03": ("Ines Talvarado", ("SENS", "THRM")),
    "N04": ("Corwin Achterby", ("PWR", "HARN")),
    "N05": ("Priyanka Solberg", ("CAST", "GLAS")),
    "N06": ("Mateus Quillfeather", ("SEAT", "TIRE")),
    "N07": ("Greta Umbarawa", ("FAST", "PACK")),
    "N08": ("Dov Lindenquist", ("MRO",)),
}
STAR_BUYERS = ("N05", "N06")  # story 3: most of the hard savings
AVOIDANCE_BUYER = "N02"  # story 3: savings are mostly cost avoidance

CATEGORY_NAMES = {
    "BATT": "Battery cells and modules",
    "PWR": "Power electronics",
    "SENS": "Sensors",
    "COMP": "Compute and chips",
    "HARN": "Wiring harnesses",
    "SEAT": "Seating and interior",
    "GLAS": "Glass",
    "CAST": "Castings and body structures",
    "FAST": "Fasteners",
    "THRM": "Thermal",
    "TIRE": "Tires and wheels",
    "PACK": "Packaging",
    "MRO": "Maintenance and supplies",
    "ITSW": "IT and software",
    "VEHC": "Vehicles (built in house)",
    "SUBA": "Subassemblies (built in house)",
}

# category -> [(name, typical price in USD, variants)]
MATERIALS = {
    "BATT": [
        ("LFP cell", 46, ["280Ah", "230Ah", "105Ah"]),
        ("NMC cell", 52, ["60Ah", "78Ah", "94Ah"]),
        ("LFP module", 940, ["12S1P", "16S1P", "24S1P", "8S2P"]),
        ("NMC module", 1480, ["12S2P", "16S2P", "24S1P", "18S1P"]),
        ("Cell contact system", 38, ["12S", "16S", "24S"]),
        ("Battery junction box", 265, ["400V", "800V", "400V with pyro fuse"]),
        ("Module busbar set", 21, ["copper", "aluminum", "flexible"]),
        ("Cell compression pad", 4.2, ["1.5mm", "2.0mm"]),
    ],
    "PWR": [
        ("Traction inverter", 1180, ["150kW", "220kW", "300kW SiC"]),
        ("Onboard charger", 640, ["7.4kW", "11kW", "19kW"]),
        ("DC-DC converter", 285, ["1.5kW", "2.5kW", "3.5kW"]),
        ("SiC MOSFET module", 172, ["650V", "1200V", "1200V half bridge"]),
        ("Gate driver board", 44, ["rev C", "rev D", "rev E"]),
        ("DC link capacitor", 58, ["450V 500uF", "900V 380uF", "900V 600uF"]),
        ("High voltage contactor", 71, ["250A", "400A", "500A"]),
        ("Current sensor", 18, ["300A", "600A", "900A"]),
        ("EMI filter", 36, ["AC side", "DC side", "charge port"]),
        ("High voltage fuse", 12, ["250A", "350A", "500A"]),
    ],
    "SENS": [
        ("Front radar module", 265, ["77GHz", "77GHz long range"]),
        ("Corner radar module", 118, ["77GHz", "79GHz"]),
        ("Roof lidar unit", 890, ["905nm", "1550nm"]),
        ("Short range lidar", 420, ["905nm", "905nm wide view"]),
        ("Surround camera", 64, ["2MP", "3MP", "8MP"]),
        ("Front camera", 145, ["8MP", "8MP stereo"]),
        ("Ultrasonic parking sensor", 9.5, ["48kHz", "58kHz", "coded"]),
        ("Inertial measurement unit", 78, ["6 axis", "6 axis high accuracy"]),
        ("Wheel speed sensor", 11, ["front", "rear"]),
        ("Battery temperature sensor", 3.4, ["NTC 10k", "NTC 100k"]),
        ("Cabin occupancy sensor", 32, ["60GHz", "seat mat"]),
        ("Steering angle sensor", 27, ["single turn", "multi turn"]),
        ("Coolant pressure sensor", 14, ["0-3 bar", "0-10 bar"]),
    ],
    "COMP": [
        ("Driver assistance computer", 1240, ["gen 2", "gen 3", "gen 3 dual"]),
        ("Vehicle SoC", 186, ["8 core", "12 core", "12 core automotive grade"]),
        ("Zone controller", 154, ["front", "rear", "cabin"]),
        ("Infotainment computer", 385, ["8GB", "16GB", "16GB dual display"]),
        ("Battery management controller", 92, ["12 cell", "16 cell", "main unit"]),
        ("LPDDR5 memory", 24, ["8GB", "16GB", "32GB"]),
        ("UFS flash storage", 31, ["128GB", "256GB", "512GB"]),
        ("Automotive microcontroller", 7.8, ["2MB", "4MB", "8MB"]),
        ("CAN FD transceiver", 1.6, ["single", "dual"]),
    ],
    "HARN": [
        ("Premium audio harness", 86, ["14 speaker"]),
        ("Main body harness", 340, ["left hand drive", "right hand drive", "long wheelbase"]),
        ("High voltage cable set", 228, ["400V", "800V", "rear axle"]),
        ("Door harness", 41, ["front left", "front right", "rear left", "rear right"]),
        ("Battery sense harness", 57, ["12S", "16S", "24S"]),
        ("Dashboard harness", 126, ["base", "premium", "head up display"]),
        ("Charge port cable", 94, ["AC", "DC", "combined"]),
        ("Seat harness", 22, ["driver", "passenger", "second row"]),
        ("Lighting harness", 29, ["front", "rear", "ambient"]),
        ("Camera coax cable", 8.6, ["2m", "4m", "6m"]),
        ("Ethernet cable assembly", 13, ["100BASE-T1", "1000BASE-T1"]),
        ("Tailgate harness", 35, ["manual", "powered"]),
        ("Ground strap", 3.9, ["200mm", "350mm"]),
    ],
    "SEAT": [
        ("Front seat assembly", 520, ["manual", "8 way power", "12 way power ventilated"]),
        ("Second row bench", 610, ["60/40 split", "40/20/40 split"]),
        ("Third row seat", 395, ["fixed", "folding"]),
        ("Seat frame", 128, ["front left", "front right", "second row"]),
        ("Seat foam set", 34, ["front", "second row", "third row"]),
        ("Seat cover set", 88, ["cloth", "vegan leather black", "vegan leather sand"]),
        ("Center console", 142, ["base", "wireless charging"]),
        ("Dashboard trim panel", 63, ["matte black", "oak finish", "brushed metal"]),
        ("Door trim panel", 71, ["front", "rear"]),
        ("Headliner", 96, ["solid roof", "glass roof"]),
        ("Floor carpet set", 47, ["five seat", "seven seat"]),
        ("Seat belt assembly", 38, ["front", "rear", "center"]),
    ],
    "GLAS": [
        ("Windshield", 164, ["acoustic", "acoustic heated", "head up display"]),
        ("Panoramic roof glass", 312, ["tinted", "low emissivity"]),
        ("Front door glass", 38, ["left", "right"]),
        ("Rear door glass", 33, ["left", "right"]),
        ("Rear window", 92, ["heated", "heated with antenna"]),
        ("Quarter glass", 26, ["left", "right", "privacy tint"]),
        ("Side mirror glass", 11, ["heated", "auto dimming"]),
    ],
    "CAST": [
        ("Rear underbody casting", 465, ["standard", "long wheelbase"]),
        ("Front underbody casting", 430, ["standard", "all wheel drive"]),
        ("Shock tower casting", 88, ["front left", "front right", "rear left", "rear right"]),
        ("Motor housing casting", 134, ["front", "rear"]),
        ("Inverter housing", 62, ["150kW", "220kW"]),
        ("Battery tray extrusion", 210, ["82 kWh", "100 kWh", "side rail"]),
        ("Crossmember", 74, ["front", "center", "rear"]),
        ("B pillar reinforcement", 52, ["left", "right"]),
        ("Door inner panel", 45, ["front left", "front right", "rear left", "rear right"]),
        ("Hood outer panel", 81, ["aluminum", "steel"]),
        ("Control arm", 57, ["front lower", "front upper", "rear"]),
        ("Steering knuckle", 66, ["left", "right"]),
        ("Subframe", 248, ["front", "rear"]),
    ],
    "FAST": [
        ("M6x20 flange bolt", 0.06, ["zinc", "black", "stainless"]),
        ("M8x25 flange bolt", 0.09, ["zinc", "black", "stainless"]),
        ("M8x40 flange bolt", 0.12, ["zinc", "stainless"]),
        ("M10x30 flange bolt", 0.17, ["zinc", "black", "stainless"]),
        ("M10x60 flange bolt", 0.24, ["zinc", "class 10.9"]),
        ("M12x45 hex bolt", 0.31, ["zinc", "class 10.9", "class 12.9"]),
        ("M14x90 subframe bolt", 0.86, ["class 10.9", "class 12.9"]),
        ("M6 flange nut", 0.04, ["zinc", "stainless"]),
        ("M8 flange nut", 0.05, ["zinc", "stainless"]),
        ("M10 lock nut", 0.08, ["zinc", "nylon insert"]),
        ("M8 weld stud", 0.07, ["25mm", "35mm"]),
        ("M6 rivet nut", 0.11, ["steel", "aluminum"]),
        ("Self piercing rivet", 0.05, ["5.3x5", "5.3x6.5"]),
        ("Structural blind rivet", 0.19, ["6.4mm", "7.8mm"]),
        ("Push in trim clip", 0.03, ["black", "gray"]),
        ("Panel retainer clip", 0.05, ["8mm", "10mm"]),
        ("High voltage ground bolt", 0.42, ["M8", "M10"]),
        ("Wheel bolt", 0.74, ["M14x1.5", "M14x1.5 black"]),
        ("Flat washer", 0.02, ["M8", "M10"]),
        ("Cable tie mount", 0.06, ["push in", "stud"]),
    ],
    "THRM": [
        ("Battery cooling plate", 118, ["82 kWh", "100 kWh", "module level"]),
        ("Heat pump unit", 545, ["R1234yf", "R744"]),
        ("Electric coolant pump", 67, ["50W", "100W", "150W"]),
        ("Coolant valve", 39, ["3 way", "4 way", "5 way"]),
        ("Radiator", 104, ["low temperature", "main"]),
        ("Condenser", 86, ["standard", "high capacity"]),
        ("Electric compressor", 298, ["34cc", "45cc"]),
        ("Cabin heater", 112, ["5kW 400V", "7kW 800V"]),
        ("Cooling fan module", 79, ["400W", "600W"]),
        ("Coolant hose", 11, ["inlet", "outlet", "battery loop"]),
        ("Thermal interface pad", 2.7, ["1mm", "2mm"]),
        ("Expansion tank", 16, ["1.5L", "2.5L"]),
    ],
    "TIRE": [
        ("All season tire", 98, ["235/55R19", "255/45R20", "265/40R21"]),
        ("Summer tire", 132, ["255/45R20", "265/40R21"]),
        ("Winter tire", 121, ["235/55R19", "255/45R20"]),
        ("Alloy wheel", 109, ["19 inch silver", "20 inch black", "21 inch forged"]),
        ("Aero wheel cover", 14, ["19 inch", "20 inch"]),
        ("Tire pressure sensor", 8.9, ["433MHz", "BLE"]),
        ("Lug nut cover", 0.9, ["black", "silver"]),
    ],
    "PACK": [
        ("Returnable tote", 17, ["600x400x220", "600x400x320", "ESD safe"]),
        ("Steel rack", 385, ["for glass", "for door panels", "for seats"]),
        ("Wooden pallet", 14, ["48x40", "48x45", "heat treated export"]),
        ("Corrugated box", 1.9, ["small", "medium", "large"]),
        ("Foam insert", 3.2, ["for radar module", "for display", "for inverter"]),
        ("Stretch film roll", 21, ["clear", "black"]),
        ("Battery shipping crate", 142, ["single module", "four module"]),
        ("Desiccant bag", 0.4, ["50g", "100g"]),
        ("Protective film", 28, ["paint", "glass"]),
    ],
    "MRO": [
        ("Cut resistant gloves", 7.5, ["size M", "size L", "size XL"]),
        ("Safety glasses", 5.4, ["clear", "tinted"]),
        ("Robot gripper pad", 46, ["type A", "type B", "type C"]),
        ("Weld tip", 2.1, ["16mm", "19mm", "ball nose"]),
        ("Hydraulic oil", 118, ["ISO 32", "ISO 46", "ISO 68"]),
        ("Conveyor belt section", 420, ["500mm", "800mm"]),
        ("Proximity switch", 34, ["M12", "M18"]),
        ("Torque tool battery", 129, ["18V", "36V"]),
        ("Compressed air filter", 58, ["5 micron", "1 micron"]),
        ("Servo motor", 940, ["750W", "1.5kW"]),
        ("Structural adhesive cartridge", 26, ["400ml", "600ml"]),
        ("Shop towel case", 31, ["blue", "white"]),
        ("Bearing", 19, ["6204", "6206", "6308"]),
        ("Drive belt", 23, ["A42", "B60"]),
        ("Machine guard panel", 210, ["1m", "2m"]),
        ("Floor marking tape", 12, ["yellow", "red"]),
    ],
    "ITSW": [
        ("ERP user license", 1150, ["professional", "limited"]),
        ("Manufacturing software subscription", 9800, ["line module", "quality module"]),
        ("Cloud hosting month", 14500, ["production", "test"]),
        ("CAD workstation", 3900, ["desktop", "mobile"]),
        ("Barcode scanner", 640, ["handheld", "fixed mount"]),
        ("Network switch", 2850, ["24 port", "48 port"]),
        ("Industrial tablet", 890, ["10 inch", "12 inch"]),
        ("Label printer", 1240, ["desktop", "industrial"]),
    ],
}  # fmt: skip

RADAR_PART = "Front radar module 77GHz"  # story 5
HARNESS_PART = "Premium audio harness 14 speaker"  # stories 5 and 6

VEHICLES = [
    ("Northline Tern hatchback standard range", 38400),
    ("Northline Tern hatchback long range", 43900),
    ("Northline Vela sedan long range", 49800),
    ("Northline Pallas SUV long range AWD", 58600),
    ("Northline Pallas SUV standard range", 51200),
    ("Northline Vela sedan performance", 61500),
]
RADAR_VEHICLE = "Northline Pallas SUV long range AWD"

SUBASSEMBLIES = [
    ("Battery pack assembly 82 kWh", 8900, ("BATT", "THRM", "HARN", "CAST", "FAST", "PWR")),
    ("Battery pack assembly 100 kWh", 10700, ("BATT", "THRM", "HARN", "CAST", "FAST", "PWR")),
    ("Front drive unit assembly", 2650, ("PWR", "CAST", "HARN", "FAST", "THRM")),
    ("Rear drive unit assembly", 2980, ("PWR", "CAST", "HARN", "FAST", "THRM")),
    ("Cockpit module assembly", 1720, ("SEAT", "COMP", "HARN", "FAST")),
    ("Front end cooling module", 960, ("THRM", "CAST", "HARN", "FAST")),
    ("Driver assistance sensor bar", 1840, ("SENS", "COMP", "HARN", "FAST")),
    ("Front left door assembly", 610, ("GLAS", "CAST", "SEAT", "HARN", "FAST")),
    ("Front right door assembly", 610, ("GLAS", "CAST", "SEAT", "HARN", "FAST")),
    ("Wheel and tire assembly", 295, ("TIRE", "FAST")),
]
