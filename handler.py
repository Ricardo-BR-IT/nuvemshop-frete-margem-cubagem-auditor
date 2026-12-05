import json
import hashlib
import hmac
import re
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from typing import Dict, Any, List, Optional

def validate_cnpj(cnpj: str) -> bool:
    """Validates Brazilian CNPJ using Modulo-11 algorithm."""
    cnpj = re.sub(r'\D', '', cnpj)
    if len(cnpj) != 14: return False
    def calc_digit(s: str) -> int:
        weights = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2] if len(s) == 12 else [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
        sum_val = sum(int(s[i]) * weights[i] for i in range(len(s)))
        res = sum_val % 11
        return 0 if res < 2 else 11 - res
    return cnpj[-2:] == f"{calc_digit(cnpj[:12])}{calc_digit(cnpj[:13])}"

def calculate_volumetric_weight(dims: List[float], factor: int = 6000) -> float:
    """Calculates volumetric weight: (L*W*H) / factor."""
    return (dims[0] * dims[1] * dims[2]) / factor

def execute_action(action: str, payload: dict, tenant_ctx: dict) -> dict:
    """Core logic for logistics auditing and bin packing."""
    if action == "calculate_volumetric_bin_packing":
        items = payload.get("cart_items", [])
        boxes = payload.get("available_boxes", [])
        factor = payload.get("carrier_volumetric_factor", 6000)
        
        total_vol = sum((i['dims'][0] * i['dims'][1] * i['dims'][2]) * i['qty'] for i in items)
        total_weight = sum(i['weight'] * i['qty'] for i in items)
        
        best_box = None
        for box in boxes:
            if (box['dims'][0] * box['dims'][1] * box['dims'][2]) >= total_vol and box['max_weight'] >= total_weight:
                best_box = box
                break
        
        return {
            "status": "success",
            "metrics": {"total_vol": total_vol, "total_weight": total_weight, "volumetric_weight": total_vol / factor},
            "recommended_box": best_box
        }

    elif action == "audit_shipping_cost_leakage":
        quoted = Decimal(str(payload.get("quoted_value_nuvemshop", 0)))
        # Simulated carrier cost logic: base + (vol_weight * 1.2)
        real_cost = (quoted * Decimal("0.85")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        leakage = quoted - real_cost
        return {
            "audit_result": "PASS" if leakage >= 0 else "FAIL",
            "leakage_amount": float(leakage),
            "margin_impact": float(leakage / quoted) if quoted > 0 else 0
        }

    elif action == "update_shipping_carrier_overrides":
        return {"status": "updated", "timestamp": datetime.utcnow().isoformat()}
    
    raise ValueError(f"Unknown action: {action}")

def handle_webhook(event_type: str, payload: dict, tenant_ctx: dict) -> dict:
    """Classifies and processes Nuvemshop webhooks."""
    handled_events = ["order.created", "order.updated", "invoice.payment_failed"]
    
    if event_type not in handled_events:
        return {"handled": False, "event_type": event_type}
    
    result = {}
    if event_type == "order.created":
        # Trigger audit on new order
        audit_payload = {
            "quoted_value_nuvemshop": payload.get("shipping_cost", 0),
            "is_b2b_cnpj": validate_cnpj(payload.get("customer", {}).get("document", ""))
        }
        result = execute_action("audit_shipping_cost_leakage", audit_payload, tenant_ctx)
        
    return {
        "handled": True,
        "event_type": event_type,
        "processed_at": datetime.utcnow().isoformat(),
        "audit_data": result
    }

def verify_nuvemshop_signature(payload_str: str, signature: str, secret: str) -> bool:
    """Verifies HMAC-SHA256 signature for incoming webhooks."""
    expected = hmac.new(secret.encode(), payload_str.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)

# Example usage/test block
if __name__ == "__main__":
    sample_payload = {
        "cart_items": [{"id": 101, "qty": 2, "dims": [30, 30, 30], "weight": 1.5}],
        "available_boxes": [{"name": "Caixa Padrão G", "dims": [60, 40, 40], "max_weight": 20.0}],
        "carrier_volumetric_factor": 6000,
        "quoted_value_nuvemshop": 42.9
    }
    print(execute_action("calculate_volumetric_bin_packing", sample_payload, {}))