import requests
import json

# Local FastAPI URL
url = "http://127.0.0.1:8000/"

# Load test JSON
with open("test_request.json") as f:
    payload = json.load(f)

# Send POST request
response = requests.post(url, json=payload)

# Print response
print(response.json())
