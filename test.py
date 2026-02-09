import httpx
import os
from dotenv import load_dotenv

load_dotenv()
DEEPSEEK_KEY = os.getenv("DEEPSEEK_API_KEY")

def test_deepseek():
    print("Testing DeepSeek API...")
    
    response = httpx.post(
        "https://api.deepseek.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {DEEPSEEK_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": "deepseek-chat",
            "messages": [{"role": "user", "content": "Say hello!"}],
            "max_tokens": 50
        },
        timeout=30.0
    )
    
    if response.status_code == 200:
        result = response.json()
        print(f"✅ Success! Response: {result['choices'][0]['message']['content']}")
    else:
        print(f"❌ Error: {response.status_code}")
        print(response.text)

if __name__ == "__main__":
    test_deepseek()