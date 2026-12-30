from datetime import datetime
from django.utils import timezone
from rest_framework.exceptions import ValidationError

def get_date_range(request):
    """
    Extracts and validates start_date and end_date from query parameters.
    Returns (start_date_obj, end_date_obj) or (None, None).
    """
    start_date_str = request.query_params.get('start_date')
    end_date_str = request.query_params.get('end_date')
    
    start_date = None
    end_date = None
    
    try:
        if start_date_str:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        if end_date_str:
            end_date = datetime.strptime(end_date_str, '%Y-%m-%d').date()
    except ValueError:
        raise ValidationError("Invalid date format. Use YYYY-MM-DD.")
        
    if start_date and end_date and start_date > end_date:
        raise ValidationError("start_date cannot be after end_date.")
        
    return start_date, end_date
