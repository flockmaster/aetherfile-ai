import requests
import json

invoke_url = "https://integrate.api.nvidia.com/v1/chat/completions"
stream = True

api_key = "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"

headers = {
  "Authorization": f"Bearer {api_key}",
  "Accept": "text/event-stream" if stream else "application/json"
}

payload = {
  "model": "moonshotai/kimi-k2.5",
  "messages": [{"role":"user","content":"你好，请回复'API连接成功'"}],
  "max_tokens": 16384,
  "temperature": 1.00,
  "top_p": 1.00,
  "stream": stream,
  "chat_template_kwargs": {"thinking":True},
}

try:
    print("Sending request to Kimi API...")
    response = requests.post(invoke_url, headers=headers, json=payload)
    
    if response.status_code != 200:
        print(f"Error: Status Code {response.status_code}")
        print(response.text)
    else:
        if stream:
            for line in response.iter_lines():
                if line:
                    decoded_line = line.decode("utf-8")
                    if decoded_line.startswith("data: "):
                        print(decoded_line[6:]) # Print data content
                    else:
                        print(decoded_line)
        else:
            print(json.dumps(response.json(), indent=2, ensure_ascii=False))

except Exception as e:
    print(f"An error occurred: {e}")
