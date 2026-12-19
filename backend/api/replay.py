import json
from pathlib import Path

FIXTURE_PATH = Path(__file__).parent / "fixtures" / "replay_demo.json"


def handler(event, context):
    body = json.loads(FIXTURE_PATH.read_text())
    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body),
    }
