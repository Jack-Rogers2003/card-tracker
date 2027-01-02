import json

from cardtracker.adapters.inbound.http.app import create_app

print(json.dumps(create_app().openapi(), indent=2, sort_keys=True))
