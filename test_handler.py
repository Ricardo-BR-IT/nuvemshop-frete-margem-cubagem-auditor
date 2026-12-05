import pytest
from handler import execute_action, handle_webhook

def test_calculate_volumetric_bin_packing_logic():
    """Test bin packing with multiple items and specific volumetric constraints."""
    payload = {
        "cart_items": [
            {"id": 101, "qty": 2, "dims": [30, 30, 30], "weight": 1.5},
            {"id": 202, "qty": 1, "dims": [10, 10, 50], "weight": 0.8}
        ],
        "available_boxes": [
            {"name": "Caixa Padrão G", "dims": [60, 40, 40], "max_weight": 20.0}
        ],
        "carrier_volumetric_factor": 6000
    }
    result = execute_action("calculate_volumetric_bin_packing", payload, {})
    
    # Calculations:
    # Vol: (30*30*30*2) + (10*10*50*1) = 54000 + 5000 = 59000
    # Weight: (1.5*2) + (0.8*1) = 3.8
    # Volumetric Weight: 59000 / 6000 = 9.8333...
    assert result["status"] == "success"
    assert result["metrics"]["total_vol"] == 59000
    assert result["metrics"]["total_weight"] == 3.8
    assert pytest.approx(result["metrics"]["volumetric_weight"], 0.001) == 9.833
    assert result["recommended_box"]["name"] == "Caixa Padrão G"

def test_audit_shipping_cost_leakage_b2b_edge_case():
    """Test audit logic with realistic B2B shipping cost values."""
    payload = {"quoted_value_nuvemshop": 150.50}
    result = execute_action("audit_shipping_cost_leakage", payload, {})
    
    # Real cost: 150.50 * 0.85 = 127.925 -> 127.93
    # Leakage: 150.50 - 127.93 = 22.57
    assert result["audit_result"] == "PASS"
    assert result["leakage_amount"] == 22.57
    assert pytest.approx(result["margin_impact"], 0.001) == 0.15

def test_handle_webhook_order_created():
    """Test webhook handler for order.created event."""
    payload = {
        "shipping_cost": 100.0,
        "customer": {"document": "11222333000181"}  # Valid CNPJ
    }
    result = handle_webhook("order.created", payload, {"tenant_id": "test_123"})
    
    assert result["handled"] is True
    assert result["event_type"] == "order.created"
    assert "audit_data" in result
    assert result["audit_data"]["audit_result"] == "PASS"

def test_resilience_and_invalid_inputs():
    """Test boundary conditions and error handling."""
    # Test unknown action
    with pytest.raises(ValueError, match="Unknown action: invalid_action"):
        execute_action("invalid_action", {}, {})
        
    # Test unhandled webhook event
    result = handle_webhook("order.deleted", {}, {})
    assert result["handled"] is False
    
    # Test zero values in bin packing
    payload = {
        "cart_items": [{"id": 0, "qty": 0, "dims": [0, 0, 0], "weight": 0}],
        "available_boxes": [{"name": "Tiny", "dims": [1, 1, 1], "max_weight": 0}],
        "carrier_volumetric_factor": 6000
    }
    result = execute_action("calculate_volumetric_bin_packing", payload, {})
    assert result["metrics"]["total_vol"] == 0
    assert result["recommended_box"]["name"] == "Tiny"

def test_update_shipping_carrier_overrides():
    """Test simple action execution."""
    result = execute_action("update_shipping_carrier_overrides", {}, {})
    assert result["status"] == "updated"
    assert "timestamp" in result