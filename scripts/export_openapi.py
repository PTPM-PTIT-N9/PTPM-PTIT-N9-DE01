from pathlib import Path
from urllib.request import urlopen
import json

folder = Path(__file__).parent / "openapi"
folder.mkdir(exist_ok=True)
for name, port in [("auth", 8001), ("product", 8002), ("inventory", 8003), ("order", 8004), ("payment", 8005)]:
    with urlopen(f"http://localhost:{port}/openapi.json", timeout=10) as response:
        data = json.load(response)
    (folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Exported {name}.json")
