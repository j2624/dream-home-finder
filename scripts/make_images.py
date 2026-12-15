import json, os, time, urllib.parse, urllib.request
jobs = json.load(open("scripts/images.json"))
todo = [j for j in jobs if not os.path.exists(j["file"])]
print(f"{len(todo)} images to make")
for n, j in enumerate(todo):
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(j["prompt"]) +
           f"?width={j.get('w',800)}&height={j.get('h',500)}&nologo=true&seed={j['seed']}")
    for attempt in range(3):
        try:
            data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "dream-home-finder"}), timeout=180).read()
            if len(data) > 20000 and data[:2] == b"\xff\xd8":
                open(j["file"], "wb").write(data); print("saved", j["file"]); break
            print("not a photo, retrying", j["file"])
        except Exception as e:
            print("error", j["file"], e)
        time.sleep(60)
    if n < len(todo) - 1:
        time.sleep(50)
