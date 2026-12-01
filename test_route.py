import urllib.request
import urllib.error

urls = [
    "http://127.0.0.1:5000/admin/dashboard",
    "http://127.0.0.1:5000/admin/reports",
    "http://127.0.0.1:5000/login",
]

for url in urls:
    try:
        response = urllib.request.urlopen(url)
        print(f"{url} --> Status: {response.status}")

    except urllib.error.HTTPError as e:
        print(f"{url} --> Status: {e.code}, URL: {e.url}")

    except Exception as e:
        print(f"{url} --> Error: {e}")