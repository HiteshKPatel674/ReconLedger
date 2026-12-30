import re

file_path = r"c:\Users\Hitesh Kumar Patel\Desktop\PAYTM\paytm_ai\payments\adapters.py"
with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Add Sniffer logic for all three adapters
sniffer_logic = """        f = StringIO(file_content.strip())
        sample = f.read(1024)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=[',', ';', '\\t'])
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(f, dialect=dialect)"""

content = re.sub(
    r"        f = StringIO\(file_content\.strip\(\)\)\n        reader = csv\.DictReader\(f\)",
    sniffer_logic,
    content
)

# 2. Replace Decimal(deposit) with Decimal(deposit.replace(',', ''))
content = content.replace("amount = Decimal(deposit)", "amount = Decimal(deposit.replace(',', ''))")
content = content.replace("amount = Decimal(withdrawal)", "amount = Decimal(withdrawal.replace(',', ''))")
content = content.replace("amount = Decimal(credit)", "amount = Decimal(credit.replace(',', ''))")
content = content.replace("amount = Decimal(debit)", "amount = Decimal(debit.replace(',', ''))")
content = content.replace("amount = Decimal(amount)", "amount = Decimal(amount.replace(',', ''))")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

print("Patched adapters.py successfully.")
