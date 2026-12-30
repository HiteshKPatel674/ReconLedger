import re
import pandas as pd
from io import StringIO
from typing import List
from dataclasses import dataclass
from decimal import Decimal
from datetime import datetime
from .models import PaymentSource

@dataclass
class NormalizedTransaction:
    date: str
    amount: Decimal
    type: str  # 'CREDIT' or 'DEBIT'
    reference: str
    narration: str
    payment_method: str = PaymentSource.OTHER
    
class BaseStatementAdapter:
    """Base class for all bank statement adapters."""
    
    def __init__(self):
        self.errors = []
        
    def parse(self, file_content: str) -> List[NormalizedTransaction]:
        """Parses the statement content and returns a list of normalized transactions."""
        raise NotImplementedError("Subclasses must implement parse()")

def _get_val(row, col_names, columns):
    # exact match first
    for col in col_names:
        if col in columns:
            val = row.get(col)
            if pd.notna(val) and str(val).strip() != '':
                return str(val).strip()
    
    # case-insensitive match
    for col in col_names:
        for actual_col in columns:
            if col.strip().lower() == str(actual_col).strip().lower():
                val = row.get(actual_col)
                if pd.notna(val) and str(val).strip() != '':
                    return str(val).strip()

    # fuzzy match: check if alphanumeric representation matches (ignores dots, spaces, etc.)
    for col in col_names:
        clean_col = re.sub(r'[^a-z0-9]', '', col.lower())
        for actual_col in columns:
            clean_actual = re.sub(r'[^a-z0-9]', '', str(actual_col).lower())
            if clean_col and clean_col in clean_actual:
                val = row.get(actual_col)
                if pd.notna(val) and str(val).strip() != '':
                    return str(val).strip()
    return ''

def _clean_amount(val: str):
    """Returns Decimal if valid, None if invalid, Decimal('0') if empty."""
    if not val:
        return Decimal('0')
    val = str(val).strip().upper()
    if val in ('', 'NAN', 'NAT', '-'):
        return Decimal('0')
    val = val.replace(',', '').replace('CR', '').replace('DR', '').strip()
    try:
        return Decimal(val)
    except:
        return None

class HDFCStatementAdapter(BaseStatementAdapter):
    """
    Pandas-based HDFC Statement Parser.
    Expected CSV columns: Date, Narration, Withdrawal, Deposit, Ref No
    """
    def parse(self, file_content: str) -> List[NormalizedTransaction]:
        results = []
        try:
            # on_bad_lines='skip' ensures trailing summary rows with fewer columns are skipped
            df = pd.read_csv(StringIO(file_content.strip()), sep=None, engine='python', on_bad_lines='skip')
        except Exception as e:
            self.errors.append({"row": 0, "error": f"Failed to parse file format: {str(e)}", "reference": ""})
            return results
            
        if df.empty:
            return results
            
        # Clean columns (strip spaces, remove BOM)
        df.columns = df.columns.astype(str).str.strip().str.replace(r'^﻿', '', regex=True)
        
        for index, row in df.iterrows():
            row_num = index + 2  # Assuming 1 header row + 1 for 0-index offset
            
            date = _get_val(row, ['Date', 'date'], df.columns)
            narration = _get_val(row, ['Narration', 'narration', 'Description', 'description'], df.columns)
            withdrawal = _get_val(row, ['Withdrawal Amt', 'Withdrawal', 'withdrawal', 'Debit'], df.columns)
            deposit = _get_val(row, ['Deposit Amt', 'Deposit', 'deposit', 'Credit'], df.columns)
            ref_no = _get_val(row, ['Reference', 'Ref No', 'reference', 'UTR'], df.columns)
            
            dep_val = _clean_amount(deposit)
            with_val = _clean_amount(withdrawal)
            
            if dep_val is None:
                self.errors.append({"row": row_num, "error": f"Invalid deposit format: {deposit}", "reference": ref_no})
                continue
            if with_val is None:
                self.errors.append({"row": row_num, "error": f"Invalid withdrawal format: {withdrawal}", "reference": ref_no})
                continue
                
            if dep_val > 0:
                tx_type = 'CREDIT'
                amount = dep_val
            elif with_val > 0:
                tx_type = 'DEBIT'
                amount = with_val
            else:
                self.errors.append({
                    "row": row_num,
                    "error": "Both deposit and withdrawal amounts are empty or invalid",
                    "reference": ref_no
                })
                continue
                
            if not ref_no or str(ref_no).lower() == 'nan':
                ref_no = ''
                
            if not date or str(date).lower() == 'nan' or str(date) == 'NaT':
                self.errors.append({
                    "row": row_num,
                    "error": "Missing Date",
                    "reference": ref_no
                })
                continue
                
            payment_method = PaymentSource.OTHER
            narration_upper = narration.upper() if narration else ''
            if 'UPI' in narration_upper:
                payment_method = 'UPI'
            elif 'NEFT' in narration_upper:
                payment_method = 'NEFT'
            elif 'RTGS' in narration_upper:
                payment_method = 'RTGS'
            elif 'IMPS' in narration_upper:
                payment_method = 'IMPS'

            results.append(NormalizedTransaction(
                date=date,
                amount=amount,
                type=tx_type,
                reference=ref_no,
                narration=narration,
                payment_method=payment_method
            ))
            
        return results

class SBIStatementAdapter(BaseStatementAdapter):
    """
    Pandas-based SBI Statement Parser.
    """
    def parse(self, file_content: str) -> List[NormalizedTransaction]:
        results = []
        try:
            df = pd.read_csv(StringIO(file_content.strip()), sep=None, engine='python', on_bad_lines='skip')
        except Exception as e:
            self.errors.append({"row": 0, "error": f"Failed to parse file format: {str(e)}", "reference": ""})
            return results
            
        if df.empty:
            return results
            
        df.columns = df.columns.astype(str).str.strip().str.replace(r'^﻿', '', regex=True)
        
        for index, row in df.iterrows():
            row_num = index + 2
            
            date = _get_val(row, ['Txn Date', 'Date'], df.columns)
            description = _get_val(row, ['Description', 'Narration'], df.columns)
            debit = _get_val(row, ['Debit', 'Withdrawal'], df.columns)
            credit = _get_val(row, ['Credit', 'Deposit'], df.columns)
            utr = _get_val(row, ['UTR', 'Ref No', 'Reference'], df.columns)
            
            cred_val = _clean_amount(credit)
            deb_val = _clean_amount(debit)
            
            if cred_val is None:
                self.errors.append({"row": row_num, "error": f"Invalid credit format: {credit}", "reference": utr})
                continue
            if deb_val is None:
                self.errors.append({"row": row_num, "error": f"Invalid debit format: {debit}", "reference": utr})
                continue
                
            if cred_val > 0:
                tx_type = 'CREDIT'
                amount = cred_val
            elif deb_val > 0:
                tx_type = 'DEBIT'
                amount = deb_val
            else:
                self.errors.append({
                    "row": row_num,
                    "error": "Both credit and debit amounts are empty or invalid",
                    "reference": utr
                })
                continue
                
            if not utr or str(utr).lower() == 'nan':
                utr = ''
                
            payment_method = PaymentSource.OTHER
            desc_upper = description.upper() if description else ''
            if 'UPI' in desc_upper:
                payment_method = 'UPI'
            elif 'NEFT' in desc_upper:
                payment_method = 'NEFT'
            elif 'RTGS' in desc_upper:
                payment_method = 'RTGS'
            elif 'IMPS' in desc_upper:
                payment_method = 'IMPS'

            results.append(NormalizedTransaction(
                date=date,
                amount=amount,
                type=tx_type,
                reference=utr,
                narration=description,
                payment_method=payment_method
            ))
            
        return results

class GenericStatementAdapter(BaseStatementAdapter):
    """
    Generic Pandas Statement Parser.
    """
    def parse(self, file_content: str) -> List[NormalizedTransaction]:
        results = []
        try:
            df = pd.read_csv(StringIO(file_content.strip()), sep=None, engine='python', on_bad_lines='skip')
        except Exception as e:
            self.errors.append({"row": 0, "error": f"Failed to parse file format: {str(e)}", "reference": ""})
            return results
            
        if df.empty:
            return results
            
        df.columns = df.columns.astype(str).str.strip().str.replace(r'^﻿', '', regex=True)
        
        for index, row in df.iterrows():
            row_num = index + 2
            
            tx_type = _get_val(row, ['type', 'Type'], df.columns).upper()
            if tx_type not in ['CREDIT', 'DEBIT']:
                self.errors.append({"row": row_num, "error": f"Invalid transaction type: {tx_type}", "reference": ""})
                continue
                
            amount_str = _get_val(row, ['amount', 'Amount'], df.columns)
            amount = _clean_amount(amount_str)
            if amount is None:
                self.errors.append({"row": row_num, "error": f"Invalid amount format: {amount_str}", "reference": ""})
                continue
                
            if amount <= 0:
                self.errors.append({"row": row_num, "error": "Amount must be greater than zero", "reference": ""})
                continue
                
            reference = _get_val(row, ['reference', 'Reference'], df.columns)
            if not reference or str(reference).lower() == 'nan':
                reference = ''
                
            date = _get_val(row, ['date', 'Date'], df.columns)
            narration = _get_val(row, ['description', 'Description', 'narration', 'Narration'], df.columns)
            
            payment_method = PaymentSource.OTHER
            narration_upper = narration.upper() if narration else ''
            if 'UPI' in narration_upper:
                payment_method = 'UPI'
            elif 'NEFT' in narration_upper:
                payment_method = 'NEFT'
            elif 'RTGS' in narration_upper:
                payment_method = 'RTGS'
            elif 'IMPS' in narration_upper:
                payment_method = 'IMPS'

            results.append(NormalizedTransaction(
                date=date,
                amount=amount,
                type=tx_type,
                reference=reference,
                narration=narration,
                payment_method=payment_method
            ))
            
        return results
