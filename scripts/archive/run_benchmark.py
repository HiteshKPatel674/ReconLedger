import os
import time
import django
from django.conf import settings

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paytm_ai.settings")
django.setup()

# Add testserver to allowed hosts dynamically
settings.ALLOWED_HOSTS.append('testserver')

from rest_framework.test import APIClient
from django.core.files.uploadedfile import SimpleUploadedFile
from authentication.models import User
from customers.models import Customer, Merchant
from invoices.models import Invoice

def run_benchmark():
    print("Initializing benchmark...")
    client = APIClient()
    
    # 1. Setup Data
    user, created = User.objects.get_or_create(email='bench@example.com')
    if created:
        user.set_password('password123')
        user.save()
        
    merchant, _ = Merchant.objects.get_or_create(owner=user, business_name="Bench Business")
    customer, _ = Customer.objects.get_or_create(merchant=merchant, name="Rahul", email="rahul@example.com", phone_number="12345")
    invoice, _ = Invoice.objects.get_or_create(merchant=merchant, customer=customer, invoice_number="INV-009", subtotal=300, total_amount=300, due_date="2025-01-01")
    
    client.force_authenticate(user=user)
    
    # 2. Benchmark Qwen (1 Cold + 2 Warm)
    transcript = "Rahul ke invoice mein 300 rupees payment record karo."
    output_lines = []
    output_lines.append(f"\n--- Benchmarking Qwen Interpret ---")
    output_lines.append(f"Transcript: {transcript}")
    
    latencies = []
    responses = []
    
    for i in range(3):
        if i == 0:
            output_lines.append("Running Request 1 (Cold Start)...")
        else:
            output_lines.append(f"Running Request {i+1} (Warm Start)...")
            
        start_time = time.time()
        response = client.post('/api/v1/voice/interpret/', {'transcript': transcript}, format='json')
        end_time = time.time()
        
        latency = end_time - start_time
        latencies.append(latency)
        try:
            responses.append(response.json())
        except:
            responses.append(response.content)
        
        if i == 0:
            output_lines.append(f"-> Cold Start Total Latency: {latency:.3f}s")
        else:
            output_lines.append(f"-> Warm Start Total Latency: {latency:.3f}s")
            
    avg_warm = sum(latencies[1:]) / 2
    min_warm = min(latencies[1:])
    max_warm = max(latencies[1:])
    
    output_lines.append("\n--- Summary ---")
    output_lines.append(f"Cold Start Latency: {latencies[0]:.3f}s")
    output_lines.append(f"Average Warm Latency: {avg_warm:.3f}s")
    output_lines.append(f"Min Warm Latency: {min_warm:.3f}s")
    output_lines.append(f"Max Warm Latency: {max_warm:.3f}s")
    output_lines.append(f"Sample response: {responses[-1]}")
    
    output_lines.append("\nCheck terminal logs for specific Qwen inner latency and Whisper latency.")
    
    with open("benchmark_results.txt", "w") as f:
        f.write("\n".join(output_lines))


if __name__ == "__main__":
    run_benchmark()
