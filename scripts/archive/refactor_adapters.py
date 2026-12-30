import os

file_path = r"c:\Users\Hitesh Kumar Patel\Desktop\PAYTM\paytm_ai\payments\adapters.py"

content = """import pandas as pd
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
    \"\"\"Base class for all bank statement adapters.\"\"\"
    
    def __init__(self):
        self.errors = []
        
    def parse(self, file_content: str) -> List[NormalizedTransaction]:
        \"\"\"Parses the statement content and returns a list of normalized transactions.\"\"\"
        raise NotImplementedError("Subclasses must implement parse()")

def _get_val(row, col_names, columns):
    for col in col_names:
        if col in columns:
            val = row.get(col)
            if pd.notna(val):
                return str(val).strip()
    return ''

class HDFCStatementAdapter(BaseStatementAdapter):
    \"\"\"
    Pandas-based HDFC Statement Parser.
    Expected CSV columns: Date, Narration, Withdrawal, Deposit, Ref No
    \"\"\"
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
        df.columns = df.columns.astype(str).str.strip().str.replace(r'^\ufeff', '', regex=True)
        
        for index, row in df.iterrows():
            row_num = index + 2  # Assuming 1 header row + 1 for 0-index offset
            
            date = _get_val(row, ['Date', 'date'], df.columns)
            narration = _get_val(row, ['Narration', 'narration', 'Description', 'description'], df.columns)
            withdrawal = _get_val(row, ['Withdrawal Amt', 'Withdrawal', 'withdrawal', 'Debit'], df.columns)
            deposit = _get_val(row, ['Deposit Amt', 'Deposit', 'deposit', 'Credit'], df.columns)
            ref_no = _get_val(row, ['Reference', 'Ref No', 'reference', 'UTR'], df.columns)
            
            if deposit and deposit != '0' and deposit != '0.0' and deposit != '0.00' and deposit.lower() != 'nan':
                tx_type = 'CREDIT'
                try:
                    amount = Decimal(deposit.replace(',', ''))
                except:
                    self.errors.append({"row": row_num, "error": f"Invalid deposit format: {deposit}", "reference": ref_no})
                    continue
            elif withdrawal and withdrawal != '0' and withdrawal != '0.0' and withdrawal != '0.00' and withdrawal.lower() != 'nan':
                tx_type = 'DEBIT'
                try:
                    amount = Decimal(withdrawal.replace(',', ''))
                except:
                    self.errors.append({"row": row_num, "error": f"Invalid withdrawal format: {withdrawal}", "reference": ref_no})
                    continue
            else:
                self.errors.append({
                    "row": row_num,
                    "error": "Both deposit and withdrawal amounts are empty or invalid",
                    "reference": ref_no
                })
                continue
                
            if not ref_no or ref_no.lower() == 'nan':
                self.errors.append({
                    "row": row_num,
                    "error": "Missing Reference",
                    "reference": ""
                })
                continue
                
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
    \"\"\"
    Pandas-based SBI Statement Parser.
    \"\"\"
    def parse(self, file_content: str) -> List[NormalizedTransaction]:
        results = []
        try:
            df = pd.read_csv(StringIO(file_content.strip()), sep=None, engine='python', on_bad_lines='skip')
        except Exception as e:
            self.errors.append({"row": 0, "error": f"Failed to parse file format: {str(e)}", "reference": ""})
            return results
            
        if df.empty:
            return results
            
        df.columns = df.columns.astype(str).str.strip().str.replace(r'^\ufeff', '', regex=True)
        
        for index, row in df.iterrows():
            row_num = index + 2
            
            date = _get_val(row, ['Txn Date', 'Date'], df.columns)
            description = _get_val(row, ['Description', 'Narration'], df.columns)
            debit = _get_val(row, ['Debit', 'Withdrawal'], df.columns)
            credit = _get_val(row, ['Credit', 'Deposit'], df.columns)
            utr = _get_val(row, ['UTR', 'Ref No', 'Reference'], df.columns)
            
            if credit and credit != '0' and credit != '0.00' and credit.lower() != 'nan':
                tx_type = 'CREDIT'
                try:
                    amount = Decimal(credit.replace(',', ''))
                except:
                    self.errors.append({"row": row_num, "error": f"Invalid credit format: {credit}", "reference": utr})
                    continue
            elif debit and debit != '0' and debit != '0.00' and debit.lower() != 'nan':
                tx_type = 'DEBIT'
                try:
                    amount = Decimal(debit.replace(',', ''))
                except:
                    self.errors.append({"row": row_num, "error": f"Invalid debit format: {debit}", "reference": utr})
                    continue
            else:
                self.errors.append({
                    "row": row_num,
                    "error": "Both credit and debit amounts are empty or invalid",
                    "reference": utr
                })
                continue
                
            if not utr or utr.lower() == 'nan':
                self.errors.append({
                    "row": row_num,
                    "error": "Missing UTR",
                    "reference": ""
                })
                continue
                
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
    \"\"\"
    Generic Pandas Statement Parser.
    \"\"\"
    def parse(self, file_content: str) -> List[NormalizedTransaction]:
        results = []
        try:
            df = pd.read_csv(StringIO(file_content.strip()), sep=None, engine='python', on_bad_lines='skip')
        except Exception as e:
            self.errors.append({"row": 0, "error": f"Failed to parse file format: {str(e)}", "reference": ""})
            return results
            
        if df.empty:
            return results
            
        df.columns = df.columns.astype(str).str.strip().str.replace(r'^\ufeff', '', regex=True)
        
        for index, row in df.iterrows():
            row_num = index + 2
            
            tx_type = _get_val(row, ['type', 'Type'], df.columns).upper()
            if tx_type not in ['CREDIT', 'DEBIT']:
                self.errors.append({"row": row_num, "error": f"Invalid transaction type: {tx_type}", "reference": ""})
                continue
                
            amount_str = _get_val(row, ['amount', 'Amount'], df.columns)
            try:
                amount = Decimal(amount_str.replace(',', ''))
            except:
                self.errors.append({"row": row_num, "error": f"Invalid amount format: {amount_str}", "reference": ""})
                continue
                
            if amount <= 0:
                self.errors.append({"row": row_num, "error": "Amount must be greater than zero", "reference": ""})
                continue
                
            reference = _get_val(row, ['reference', 'Reference'], df.columns)
            if not reference or reference.lower() == 'nan':
                self.errors.append({"row": row_num, "error": "Reference is required", "reference": ""})
                continue
                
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
"""

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("Adapters successfully refactored to Pandas")
