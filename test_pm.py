import requests

payload = {
    "context": "Project Idea: Build a simple task manager.",
    "instruction": "Output a JSON array with one task: [{\"agent\":\"Principal Software Engineer\",\"description\":\"Build backend\"}]"
}

try:
    r = requests.post("http://localhost:8004/run", json=payload, timeout=10)
    print("Status Code:", r.status_code)
    print("Response:", r.text)
except Exception as e:
    print("Error:", e)