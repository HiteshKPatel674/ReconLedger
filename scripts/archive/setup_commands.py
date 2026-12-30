import os

# Create __init__.py files in the management and commands directories
os.makedirs(r'd:\PROJECTS\PAYTM\paytm_ai\payments\management\commands', exist_ok=True)
with open(r'd:\PROJECTS\PAYTM\paytm_ai\payments\management\__init__.py', 'w') as f:
    pass
with open(r'd:\PROJECTS\PAYTM\paytm_ai\payments\management\commands\__init__.py', 'w') as f:
    pass
