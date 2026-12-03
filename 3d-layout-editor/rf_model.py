"""Versioned RSSI physics model for the rotating-furniture editor."""
from __future__ import annotations
import math
from types import SimpleNamespace

MODEL_VERSION = "rf-physics-2026.12.03-v2"
RF_FLOOR_LOSS_DB = {"sofa": 0.0207, "tv": 0.0845, "fridge": 5.3819}

KIND_TABLE = (
    (("砖墙240", "砖墙 240", "brick_240"), "brick_240", 2.2),
    (("砖墙120", "砖墙 120", "brick_120"), "brick_120", 2.2),
    (("木门", "wood door", "wood_door"), "wood_door", 2.1),
    (("玻璃窗", "window", "glass_window"), "glass_window", 1.2),
    (("混凝土", "concrete"), "concrete", 2.2),
    (("金属板", "metal panel", "metal_panel"), "metal_panel", 2.0),
    (("床头柜", "nightstand"), "nightstand", 0.55),
    (("边几", "side_table", "side table"), "side_table", 0.55),
    (("沙发", "sofa", "couch"), "sofa", 0.86),
    (("茶几", "coffee"), "coffee_table", 0.45),
    (("餐桌", "dining", "饭桌"), "table", 0.75),
    (("电视柜", "tv stand", "tv_stand"), "tv_stand", 0.5),
    (("电视", "tv", "屏幕", "screen"), "tv", 0.62),
    (("床", "bed"), "bed", 0.56),
    (("椅", "chair", "凳", "stool"), "chair", 0.95),
    (("桌", "desk", "table"), "desk", 0.75),
    (("衣柜", "wardrobe", "柜", "cabinet", "书架", "shelf", "置物架", "架子", "储物"), "cabinet", 1.85),
    (("冰箱", "fridge"), "fridge", 1.82),
    (("洗衣机", "washer"), "washer", 0.92),
    (("空调", "aircon"), "aircon", 1.9),
    (("绿植", "plant", "花"), "plant", 1.05),
    (("地毯", "rug", "carpet"), "rug", 0.02),
    (("箱", "box", "柜子"), "box", 0.7),
)

def classify(name: str) -> tuple[str, float]:
    text = str(name or "").lower()
    for keys, kind, height in KIND_TABLE:
        if any(k in text for k in keys):
            return kind, height
    return "box", 0.75

BANDS = {
    "2.4g": {"label": "2.4 GHz", "freq_mhz": 2437.0},
    "5g": {"label": "5 GHz", "freq_mhz": 5180.0},
}

DEFAULT_BAND = "2.4g"

MATERIALS = {
    "synthetic": {"label": "合成材料", "thickness_mm": 20, "loss": {"2.4g": 2.0, "5g": 3.0}},
    "asbestos": {"label": "石棉", "thickness_mm": 8, "loss": {"2.4g": 3.0, "5g": 4.0}},
    "wood_door": {"label": "木门", "thickness_mm": 40, "loss": {"2.4g": 3.0, "5g": 4.0}},
    "glass_window": {"label": "玻璃窗", "thickness_mm": 50, "loss": {"2.4g": 4.0, "5g": 7.0}},
    "tinted_glass": {"label": "有色厚玻璃", "thickness_mm": 80, "loss": {"2.4g": 8.0, "5g": 10.0}},
    "brick_120": {"label": "砖墙 120mm", "thickness_mm": 120, "loss": {"2.4g": 10.0, "5g": 20.0}},
    "brick_240": {"label": "砖墙 240mm", "thickness_mm": 240, "loss": {"2.4g": 15.0, "5g": 25.0}},
    "bulletproof_glass": {"label": "防弹玻璃", "thickness_mm": 120, "loss": {"2.4g": 25.0, "5g": 35.0}},
    "concrete": {"label": "混凝土", "thickness_mm": 240, "loss": {"2.4g": 25.0, "5g": 30.0}},
    "metal": {"label": "金属", "thickness_mm": 80, "loss": {"2.4g": 30.0, "5g": 35.0}},
    # 家具材质（拍照识别 / 手动指定）
    "wood": {"label": "木材", "thickness_mm": 20, "loss": {"2.4g": 4.0, "5g": 6.0}},
    "fabric": {"label": "布艺软包", "thickness_mm": 20, "loss": {"2.4g": 1.0, "5g": 2.0}},
    "leather": {"label": "皮革", "thickness_mm": 20, "loss": {"2.4g": 2.0, "5g": 3.0}},
    "glass": {"label": "玻璃", "thickness_mm": 10, "loss": {"2.4g": 4.0, "5g": 7.0}},
    "plastic": {"label": "塑料", "thickness_mm": 15, "loss": {"2.4g": 1.0, "5g": 2.0}},
    "stone": {"label": "石材", "thickness_mm": 30, "loss": {"2.4g": 10.0, "5g": 15.0}},
}

KIND_MATERIAL = {
    "sofa": "fabric",
    "bed": "fabric",
    "cabinet": "wood",
    "nightstand": "wood",
    "side_table": "wood",
    "desk": "wood",
    "table": "wood",
    "chair": "wood",
    "coffee_table": "wood",
    "tv": "glass",
    "tv_stand": "wood",
    "fridge": "metal",
    "washer": "metal",
    "plant": "plastic",
    "rug": "fabric",
    "aircon": "plastic",
    "box": "plastic",
    "brick_120": "brick_120",
    "brick_240": "brick_240",
    "wood_door": "wood_door",
    "glass_window": "glass_window",
    "concrete": "concrete",
    "metal_panel": "metal",
}

MATERIAL_SCALE = {"fridge": 0.35, "washer": 0.3, "tv": 0.5, "aircon": 0.3}

TX_EIRP_DBM = 22.0

CLUTTER_DB = 6.0

AP_HEIGHT_M = 0.15

RX_HEIGHT_M = 0.02

QUALITY_THRESHOLDS = (-40.0, -35.0, -30.0, -25.0)

QUALITY_LABELS = ("弱", "偏弱", "中", "好", "强")

def _segment_hits_rect(x1, y1, x2, y2, xmin, ymin, xmax, ymax) -> bool:
    """Liang-Barsky：线段是否与轴对齐矩形相交。"""
    dx = x2 - x1
    dy = y2 - y1
    p = (-dx, dx, -dy, dy)
    q = (x1 - xmin, xmax - x1, y1 - ymin, ymax - y1)
    u1, u2 = 0.0, 1.0
    for pi, qi in zip(p, q):
        if abs(pi) < 1e-12:
            if qi < 0:
                return False
        else:
            r = qi / pi
            if pi < 0:
                if r > u2:
                    return False
                u1 = max(u1, r)
            else:
                if r < u1:
                    return False
                u2 = min(u2, r)
    return u1 <= u2

def _segment_hits_furniture(ax, ay, bx, by, item) -> bool:
    """线段（AP 到测点）是否穿过旋转矩形的家具：变换到局部坐标后判相交。"""
    a = -math.radians(item.angle)
    ca, sa = math.cos(a), math.sin(a)
    dx, dy = ax - item.cx, ay - item.cy
    ax_l = dx * ca - dy * sa
    ay_l = dx * sa + dy * ca
    dx, dy = bx - item.cx, by - item.cy
    bx_l = dx * ca - dy * sa
    by_l = dx * sa + dy * ca
    return _segment_hits_rect(
        ax_l, ay_l, bx_l, by_l, -item.w / 2, -item.d / 2, item.w / 2, item.d / 2
    )

def _material_loss(item, kind: str, band: str, height_m: float, ap_height_m: float = AP_HEIGHT_M) -> tuple[float, str]:
    """穿透损耗：用户指定材质优先，否则按家具类型推断。

    自动推断时家电按薄壳折减；手动选材质则按材料表原值计算。
    """
    override = item.material if item.material in MATERIALS else ""
    if override:
        material = override
        scale = 1.0
    else:
        material = KIND_MATERIAL.get(kind, "synthetic")
        scale = MATERIAL_SCALE.get(kind, 1.0)
    base = MATERIALS[material]["loss"][band] * scale
    if (
        not override and band == "2.4g"
        and 0.10 <= ap_height_m <= 0.20
        and 0.01 <= RX_HEIGHT_M <= 0.05
        and kind in RF_FLOOR_LOSS_DB
    ):
        return RF_FLOOR_LOSS_DB[kind], material
    height = max(float(height_m or 0.0), 0.0)
    if height <= 0.3:
        return 0.0, material
    factor = 1.0 if height >= 1.0 else (height - 0.3) / 0.7
    return base * max(0.0, min(1.0, factor)), material

def _estimated_components(item, kind, scale):
    """Return estimated part boxes in the unrotated furniture frame."""
    x1, y1, x2, y2 = item.x1, item.y1, item.x2, item.y2
    height = (0.74 if kind in ("desk", "table") else 0.92) * scale
    leg_width = min(0.08, 0.035 * scale)
    if kind in ("desk", "table"):
        boxes = [(x1, y1, height - 0.025 * scale, x2, y2, height)]
        for x in (x1 + 0.08, x2 - 0.08 - leg_width):
            boxes.append((x, y1 + 0.04, 0, x + leg_width, y2 - 0.04, 0.06 * scale))
            boxes.append((
                x, (y1 + y2) / 2 - leg_width / 2, 0.06 * scale,
                x + leg_width, (y1 + y2) / 2 + leg_width / 2, height,
            ))
        return boxes
    seat_height = 0.45 * scale
    boxes = [
        (x1, y1, seat_height - 0.04 * scale, x2, y2, seat_height),
        (x2 - 0.04 * scale, y1, seat_height, x2, y2, height),
    ]
    for x in (x1 + 0.06, x2 - 0.06 - leg_width):
        for y in (y1 + 0.06, y2 - 0.06 - leg_width):
            boxes.append((x, y, 0, x + leg_width, y + leg_width, seat_height))
    return boxes


def _segment_hits_box(start, end, box):
    low, high = 0.0, 1.0
    for origin, target, minimum, maximum in zip(start, end, box[:3], box[3:]):
        delta = target - origin
        if abs(delta) < 1e-12:
            if not minimum <= origin <= maximum:
                return False
        else:
            entry, exit = sorted(((minimum - origin) / delta, (maximum - origin) / delta))
            low, high = max(low, entry), min(high, exit)
            if low > high:
                return False
    return True


def _component_obstructed(item, kind, ax, ay, bx, by, ap_height):
    """Transform the ray into the furniture's unrotated local frame."""
    angle = -math.radians(item.angle)
    ca, sa = math.cos(angle), math.sin(angle)
    def local(x, y, z):
        dx, dy = x - item.cx, y - item.cy
        return dx * ca - dy * sa, dx * sa + dy * ca, z
    bounds = SimpleNamespace(
        x1=-item.w / 2, x2=item.w / 2,
        y1=-item.d / 2, y2=item.d / 2,
    )
    return any(
        _segment_hits_box(
            local(ax, ay, ap_height), local(bx, by, RX_HEIGHT_M), box
        )
        for box in _estimated_components(bounds, kind, 1.0)
    )


def simulate_layout(layout: Layout, band: str = DEFAULT_BAND) -> dict:
    if band not in BANDS:
        band = DEFAULT_BAND
    frequency_mhz = BANDS[band]["freq_mhz"]
    spec = layout.spec
    ap_x, ap_y = spec.center(layout.ap)
    ap_h = max(0.1, float(getattr(layout, "ap_height_m", None) or AP_HEIGHT_M))
    points = []

    for cell in spec.all_cells():
        cx, cy = spec.center(cell)
        dx = cx - ap_x
        dy = cy - ap_y
        distance = max(0.8, (dx * dx + dy * dy + (ap_h - RX_HEIGHT_M) ** 2) ** 0.5)
        fspl = 20.0 * math.log10(distance) + 20.0 * math.log10(frequency_mhz) - 27.55

        penetration = 0.0
        hit_materials = []
        for item in layout.furniture:
            kind, height = classify(item.name)
            loss, material = _material_loss(item, kind, band, height, ap_h)
            if loss <= 0:
                continue
            if kind in ("desk", "table", "chair"):
                obstructed = _component_obstructed(item, kind, ap_x, ap_y, cx, cy, ap_h)
            else:
                obstructed = _segment_hits_furniture(ap_x, ap_y, cx, cy, item)
            if obstructed:
                penetration += loss
                hit_materials.append(
                    {"label": MATERIALS[material]["label"], "db": round(loss, 1)}
                )
        penetration = min(penetration, 40.0)

        rssi = TX_EIRP_DBM - fspl - penetration - CLUTTER_DB
        quality = 0
        for threshold in QUALITY_THRESHOLDS:
            if rssi >= threshold:
                quality += 1

        points.append(
            {
                "row": cell[0],
                "column": cell[1],
                "label": spec.label(cell),
                "x_m": round(cx, 4),
                "y_m": round(cy, 4),
                "distance_m": round(distance, 3),
                "penetration_db": round(penetration, 2),
                "materials": hit_materials,
                "rssi_dbm": round(rssi, 2),
                "quality": quality,
                "quality_label": QUALITY_LABELS[quality],
            }
        )

    values = [p["rssi_dbm"] for p in points]
    counts = [sum(1 for p in points if p["quality"] == q) for q in range(5)]
    return {
        "points": points,
        "stats": {
            "min_dbm": round(min(values), 2),
            "max_dbm": round(max(values), 2),
            "mean_dbm": round(sum(values) / len(values), 2),
            "strong_cells": counts[3] + counts[4],
            "quality_counts": counts,
        },
        "params": {
            "model_version": MODEL_VERSION,
            "geometry_profile": "rotated_estimated_components_v2",
            "floor_loss_profile": "sionna_extended_provisional_v1",
            "floor_loss_active": band == "2.4g" and 0.10 <= ap_h <= 0.20,
            "geometry_note": "桌椅尺寸暂估；低位扩展家具参数来自仿真，尚无对应家具实测。",
            "band": band,
            "frequency_mhz": frequency_mhz,
            "tx_eirp_dbm": TX_EIRP_DBM,
            "clutter_db": CLUTTER_DB,
            "ap_height_m": round(ap_h, 2),
            "rx_height_m": RX_HEIGHT_M,
            "thresholds_dbm": list(QUALITY_THRESHOLDS),
            "quality_labels": list(QUALITY_LABELS),
            "materials": MATERIALS,
            "note": "简化物理模型，穿透衰减按材料表与频段取值；用于展示相对变化，非实测标定。",
        },
    }


def get_model_info():
    return {
        "model_version": MODEL_VERSION,
        "model_type": "physical_rssi",
        "default_tx_height_m": AP_HEIGHT_M,
        "rx_height_m": RX_HEIGHT_M,
        "rotated_components": True,
        "floor_losses_db": RF_FLOOR_LOSS_DB,
        "neural_weights_retrained": False,
        "validation": "Simulation consistency with estimated geometry; real furniture validation pending.",
    }
