from decimal import Decimal, InvalidOperation
from bills.models import HandwrittenBill, BillStatus

def _get_val(data_dict, key):
    # Handles both flat format {"total_amount": "100"} and nested {"total_amount": {"value": "100"}}
    val = data_dict.get(key)
    if isinstance(val, dict):
        return val.get('value')
    return val

def validate_extracted_data(bill: HandwrittenBill) -> list[str]:
    """
    Deterministically validates the financial calculations of the extracted data.
    If valid, updates status to VALIDATED.
    If invalid, updates status to REVIEW_REQUIRED and records the errors.
    """
    errors = []
    data = bill.extracted_data
    
    if not data:
        errors.append("No extracted data found.")
        _fail_validation(bill, errors)
        return errors

    try:
        # Validate items
        items = data.get('items', [])
        if not items:
            errors.append("No items found in the bill.")
            
        calculated_subtotal = Decimal('0.00')
        
        for i, item in enumerate(items):
            try:
                qty = Decimal(str(item.get('quantity', '0')))
                price = Decimal(str(item.get('unit_price', '0')))
                total = Decimal(str(item.get('total_price', '0')))
                
                if qty < 0 or price < 0 or total < 0:
                    errors.append(f"Item {i+1} has negative values.")
                    
                expected_total = qty * price
                if abs(expected_total - total) > Decimal('0.01'):
                    errors.append(f"Item {i+1} math error: {qty} * {price} = {expected_total}, but extracted total is {total}.")
                
                calculated_subtotal += expected_total
            except (InvalidOperation, TypeError, ValueError):
                errors.append(f"Item {i+1} has malformed numerical values.")

        # Validate invoice-level totals
        try:
            subtotal_str = _get_val(data, 'subtotal') or '0'
            extracted_subtotal = Decimal(str(subtotal_str))
            
            tax_str = _get_val(data, 'tax_amount') or '0'
            tax = Decimal(str(tax_str))
            
            discount_str = _get_val(data, 'discount_amount') or '0'
            discount = Decimal(str(discount_str))
            
            total_str = _get_val(data, 'total_amount')
            if not total_str:
                errors.append("Missing mandatory field: total_amount.")
                extracted_total = Decimal('0.00')
            else:
                extracted_total = Decimal(str(total_str))
            
            if abs(calculated_subtotal - extracted_subtotal) > Decimal('0.01'):
                errors.append(f"Subtotal math error: Sum of items is {calculated_subtotal}, but extracted subtotal is {extracted_subtotal}.")
                
            expected_final_total = calculated_subtotal + tax - discount
            
            if abs(expected_final_total - extracted_total) > Decimal('0.01'):
                errors.append(f"Total amount math error: {calculated_subtotal} + {tax} - {discount} = {expected_final_total}, but extracted total is {extracted_total}.")
                
        except (InvalidOperation, TypeError, ValueError):
            errors.append("Invoice totals have malformed numerical values.")
            
    except Exception as e:
        errors.append(f"Unexpected validation error: {str(e)}")

    if errors:
        _fail_validation(bill, errors)
    else:
        bill.status = BillStatus.VALIDATED
        bill.error_info = ""
        bill.save(update_fields=['status', 'error_info', 'updated_at'])
        
    return errors

def _fail_validation(bill: HandwrittenBill, errors: list[str]):
    bill.status = BillStatus.REVIEW_REQUIRED
    bill.error_info = "\n".join(errors)
    bill.save(update_fields=['status', 'error_info', 'updated_at'])
