import requests

url = "https://api.scrapingdog.com/profile"

params = {
    "api_key": "6a04a5668e4e7b8f4ee8aa9c",
    "id": "saima-kausar-10679821a",
    "type": "profile",
    "premium": "true",
    "webhook": "false",
    "fresh": "false"
}

response = requests.get(url, params=params)

if response.status_code == 200:
    data = response.json()
    print(data)
elif response.status_code == 202:
    print("Job accepted. Results will be available in 2-3 minutes.")
else:
    print(f"Request failed with status code: {response.status_code}")