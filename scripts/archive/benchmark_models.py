import os
import time
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "paytm_ai.settings")
django.setup()

from voice.services import IntentExtractionService

def run_benchmark():
    models_to_test = [
        "qwen2.5:1.5b",
        "qwen2.5:0.5b"
    ]
    
    transcripts = [
        {
            "text": "Rahul ke invoice mein 300 rupees payment record karo.",
            "expected_intent": "RECORD_PAYMENT",
            "expected_customer": "Rahul",
            "expected_invoice": None,
            "expected_amount": 300
        },
        {
            "text": "Show me my pending payments.",
            "expected_intent": "SHOW_PENDING_PAYMENTS",
            "expected_customer": None,
            "expected_invoice": None,
            "expected_amount": None
        },
        {
            "text": "Rahul ka invoice dikhao.",
            "expected_intent": "SHOW_INVOICE",
            "expected_customer": "Rahul",
            "expected_invoice": None,
            "expected_amount": None
        },
        {
            "text": "INV-009 ka status kya hai?",
            "expected_intent": "SHOW_INVOICE",
            "expected_customer": None,
            "expected_invoice": "INV-009",
            "expected_amount": None
        },
        {
            "text": "Rahul ne 500 rupees pay kiye hain.",
            "expected_intent": "RECORD_PAYMENT",
            "expected_customer": "Rahul",
            "expected_invoice": None,
            "expected_amount": 500
        },
        {
            "text": "Kaunse customers ka payment pending hai?",
            "expected_intent": "SHOW_PENDING_PAYMENTS",
            "expected_customer": None,
            "expected_invoice": None,
            "expected_amount": None
        },
        {
            "text": "Invoice 700 ka banao Rahul ke liye.",
            "expected_intent": "UNSUPPORTED_INTENT",
            "expected_customer": None,
            "expected_invoice": None,
            "expected_amount": None
        },
        {
            "text": "Payment received hua hai ya nahi?",
            "expected_intent": "SHOW_PENDING_PAYMENTS", # or SHOW_REVIEW_QUEUE
            "expected_customer": None,
            "expected_invoice": None,
            "expected_amount": None
        }
    ]
    
    latency_transcript = "Rahul ke invoice mein 300 rupees payment record karo."
    
    output_lines = []
    
    for model in models_to_test:
        print(f"MODEL: {model}")
        output_lines.append(f"\n=================================")
        output_lines.append(f"MODEL: {model}")
        output_lines.append(f"=================================")
        
        # 1. Latency Benchmark
        latencies = []
        
        if model == "qwen3:4b":
            # Skip latency benchmark for Qwen3 because it takes hours. Use Phase 17 data.
            print(f"  [{model}] Skipping latency benchmark (using Phase 17 data)...")
            output_lines.append(f"\nLatency Profile (from Phase 17):")
            output_lines.append(f"Cold Start: 77.20s")
            output_lines.append(f"Warm 1: 45.86s")
            output_lines.append(f"Warm 2: 81.58s")
            output_lines.append(f"Warm 3: 258.28s")
            output_lines.append(f"Warm 4: 156.74s")
            output_lines.append(f"Warm 5: 35.42s")
            output_lines.append(f"Average Warm: 115.58s")
            output_lines.append(f"Min Warm: 35.42s")
            output_lines.append(f"Max Warm: 258.28s")
        else:
            for i in range(6):
                if i == 0:
                    print(f"  [{model}] Cold Start request...")
                else:
                    print(f"  [{model}] Warm Start request {i}...")
                    
                start_time = time.time()
                try:
                    # Direct call to bypass Django views/DB logic and focus ONLY on LLM latency
                    extraction = IntentExtractionService.extract_intent(latency_transcript, model_override=model)
                    end_time = time.time()
                    latency = end_time - start_time
                    latencies.append(latency)
                except Exception as e:
                    print(f"  [{model}] ERROR: {str(e)}")
                    # Append a massive latency if it fails to ensure we don't count it as fast
                    latencies.append(999.0)
                    
            if len(latencies) == 6:
                avg_warm = sum(latencies[1:]) / 5
                min_warm = min(latencies[1:])
                max_warm = max(latencies[1:])
                
                output_lines.append(f"\nLatency Profile:")
                output_lines.append(f"Cold Start: {latencies[0]:.2f}s")
                output_lines.append(f"Warm 1: {latencies[1]:.2f}s")
                output_lines.append(f"Warm 2: {latencies[2]:.2f}s")
                output_lines.append(f"Warm 3: {latencies[3]:.2f}s")
                output_lines.append(f"Warm 4: {latencies[4]:.2f}s")
                output_lines.append(f"Warm 5: {latencies[5]:.2f}s")
                output_lines.append(f"Average Warm: {avg_warm:.2f}s")
                output_lines.append(f"Min Warm: {min_warm:.2f}s")
                output_lines.append(f"Max Warm: {max_warm:.2f}s")
            
        # 2. Correctness Benchmark
        output_lines.append("\nCorrectness Benchmark:")
        output_lines.append("Transcript | Intent Correct | Entities Correct | Latency")
        
        for case in transcripts:
            print(f"  [{model}] Testing case: {case['text']}")
            start_time = time.time()
            try:
                extraction = IntentExtractionService.extract_intent(case['text'], model_override=model)
                latency = time.time() - start_time
                
                # Check Intent
                intent_correct = (extraction.intent == case['expected_intent'])
                # Allow SHOW_REVIEW_QUEUE for case 8 as an acceptable alternative
                if case['text'] == "Payment received hua hai ya nahi?" and extraction.intent in ["SHOW_PENDING_PAYMENTS", "SHOW_REVIEW_QUEUE"]:
                    intent_correct = True
                    
                # Check Entities
                data = extraction.data
                entities_correct = True
                
                # We check substring for customer name because exact match might differ slightly
                if case['expected_customer'] and (not data.customer_name or case['expected_customer'].lower() not in data.customer_name.lower()):
                    entities_correct = False
                elif not case['expected_customer'] and data.customer_name:
                    entities_correct = False
                    
                if case['expected_invoice'] and (not data.invoice_number or case['expected_invoice'].lower() not in data.invoice_number.lower()):
                    entities_correct = False
                elif not case['expected_invoice'] and data.invoice_number:
                    entities_correct = False
                    
                if case['expected_amount'] and data.amount != case['expected_amount']:
                    entities_correct = False
                elif not case['expected_amount'] and data.amount:
                    entities_correct = False
                    
                # Format output
                intent_mark = "Yes" if intent_correct else f"No ({extraction.intent})"
                entity_mark = "Yes" if entities_correct else f"No (Cust:{data.customer_name}, Inv:{data.invoice_number}, Amt:{data.amount})"
                
                output_lines.append(f"{case['text']} | {intent_mark} | {entity_mark} | {latency:.2f}s")
            except Exception as e:
                output_lines.append(f"{case['text']} | Error | Error | Error")
                
        # Write incrementally
        with open("benchmark_models_results.txt", "w", encoding='utf-8') as f:
            f.write("\n".join(output_lines))
            
    print("Benchmark complete! Check benchmark_models_results.txt")

if __name__ == "__main__":
    run_benchmark()
