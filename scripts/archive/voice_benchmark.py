import os
import time
import django
import sys
from gtts import gTTS
import tempfile
import warnings

# Setup Django environment to load settings
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'paytm_ai.settings')
django.setup()

from voice.services import VoiceTranscriptionService

PHRASES = [
    "Rahul ke invoice mein 200 rupaye payment record karo.",
    "Rahul ke liye 700 ka invoice banao.",
    "Rahul ke liye 700 ka invoice banao aur 300 rupaye payment record karo.",
    "Show me Rahul's pending payments.",
    "Invoice INV-009 ka status batao.",
    "Rahil ke invoice mein do sau rupaye payment record karo.",
    "Customer Rahul ka pending amount batao.",
    "Invoice 67 mein 300 rupees payment record karo."
]

def run_benchmark():
    warnings.filterwarnings("ignore")
    print("=" * 80)
    print("VOICE TRANSCRIPTION BENCHMARK")
    print("=" * 80)
    
    # Pre-load the model so the first query doesn't skew latency
    print("Loading Whisper model...")
    VoiceTranscriptionService.get_model()
    
    total_latency = 0
    
    for i, phrase in enumerate(PHRASES):
        print(f"\n[Test {i+1}/8]")
        print(f"Expected: \"{phrase}\"")
        
        # 1. Synthesize audio
        fd, tmp_path = tempfile.mkstemp(suffix=".mp3")
        os.close(fd)
        
        try:
            # We use 'hi' for Indian phrases, though gTTS might pronounce English words with an accent,
            # which is realistic for Indian users. For english phrase we use en-in.
            lang = 'en-in' if "pending payments" in phrase else 'hi'
            tts = gTTS(text=phrase, lang=lang)
            tts.save(tmp_path)
            
            # 2. Transcribe
            start = time.time()
            transcript, language = VoiceTranscriptionService.transcribe(tmp_path)
            latency = time.time() - start
            total_latency += latency
            
            print(f"Actual  : \"{transcript}\"")
            print(f"Latency : {latency:.3f}s")
            print(f"Language: {language}")
            
        finally:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
                
    print("=" * 80)
    print(f"Benchmark Complete. Average Latency: {total_latency/len(PHRASES):.3f}s")
    print("=" * 80)

if __name__ == "__main__":
    run_benchmark()
