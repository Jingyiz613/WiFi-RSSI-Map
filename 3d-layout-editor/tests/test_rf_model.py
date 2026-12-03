import csv
import io
import json
import math
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

EDITOR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EDITOR))
import rf_model
import server
from layout import Layout, Furniture


class PhysicsIntegrationTests(unittest.TestCase):
    def payload(self):
        return {"room": {"rows": 7, "columns": 9, "width_m": 8.23, "height_m": 6.95}, "ap": "P68"}

    def test_legacy_layout_and_height_roundtrip(self):
        layout = Layout.from_dict(self.payload())
        self.assertEqual(layout.ap_height_m, 0.15)
        data = layout.to_dict()
        data["ap_height_m"] = 1.8
        restored = Layout.from_dict(data)
        result = server.simulate_layout(restored)
        self.assertEqual(result["params"]["ap_height_m"], 1.8)
        self.assertEqual(result["params"]["rx_height_m"], 0.02)
        self.assertFalse(result["params"]["floor_loss_active"])

    def test_rotated_component_ray_invariance(self):
        item = Furniture("椅子", 4.0, 3.0, 0.8, 0.7)
        rays = [(2, 3, 5, 3), (4, 1, 4, 5), (3, 2, 5, 4)]
        for angle in (0, 37, 90, 180):
            theta = math.radians(angle)
            def rotate(x, y):
                dx, dy = x - 4, y - 3
                return 4 + dx * math.cos(theta) - dy * math.sin(theta), 3 + dx * math.sin(theta) + dy * math.cos(theta)
            for ax, ay, bx, by in rays:
                item.angle = 0
                expected = rf_model._component_obstructed(item, "chair", ax, ay, bx, by, 0.15)
                item.angle = angle
                a, b = rotate(ax, ay), rotate(bx, by)
                self.assertEqual(rf_model._component_obstructed(item, "chair", *a, *b, 0.15), expected)

    def test_floor_profile_is_limited_to_default_material_and_height(self):
        item = Furniture("冰箱", 4, 3, 0.75, 0.75)
        self.assertEqual(rf_model._material_loss(item, "fridge", "2.4g", 1.82, .15)[0], 5.3819)
        self.assertEqual(rf_model._material_loss(item, "fridge", "2.4g", 1.82, 1.0)[0], 10.5)
        item.material = "metal"
        self.assertEqual(rf_model._material_loss(item, "fridge", "2.4g", 1.82, .15)[0], 30.0)

    def test_recommendation_and_ai_use_the_shared_physics_entry(self):
        layout = Layout.from_dict(self.payload())
        with patch.object(server, "simulate_layout", wraps=server.simulate_layout) as predictor:
            best = server.best_ap_position(layout)
            self.assertGreater(predictor.call_count, 1)
            candidate = Layout.from_dict({**self.payload(), "ap": best["label"]})
            self.assertEqual(server.simulate_layout(candidate)["stats"]["min_dbm"], best["min_dbm"])
        captured = {}
        def infer(environment, path):
            with open(path, encoding="utf-8") as stream:
                captured["rows"] = list(csv.DictReader(stream))
            return {"ok": True}
        with patch.object(server, "_predict_inprocess", side_effect=infer), patch.object(server, "simulate_layout", wraps=server.simulate_layout) as predictor:
            self.assertTrue(server.predict_layout({"layout": self.payload(), "input": "layout"})["ok"])
            self.assertEqual(predictor.call_count, 1)
            self.assertEqual(len(captured["rows"]), len(server._read_example_ids()))

    def test_normal_http_api(self):
        service = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=service.serve_forever, daemon=True).start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        base = f"http://127.0.0.1:{service.server_port}"
        try:
            with opener.open(base + "/api/model") as response:
                self.assertEqual(json.load(response)["model_version"], rf_model.MODEL_VERSION)
            request = urllib.request.Request(base + "/api/simulate", data=json.dumps(self.payload()).encode(), headers={"Content-Type": "application/json"})
            with opener.open(request) as response:
                result = json.load(response)
            self.assertEqual(len(result["points"]), 63)
            self.assertEqual(result["params"]["model_version"], rf_model.MODEL_VERSION)
            self.assertTrue(all(math.isfinite(p["rssi_dbm"]) for p in result["points"]))
        finally:
            service.shutdown()
            service.server_close()


if __name__ == "__main__":
    unittest.main()
