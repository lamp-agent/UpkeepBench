"""Optional adapter for a local chat-completions service on the loopback interface."""
import argparse
from http.client import HTTPConnection
import json
import sys


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, required=True)
    cli.add_argument("--model", required=True)
    args = cli.parse_args()
    observation = json.load(sys.stdin.buffer)
    data = {"model": args.model, "temperature": 0, "seed": 42, "max_tokens": 2048,
            "stream": False, "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": observation.pop("instructions")},
                {"role": "user", "content": json.dumps(observation, ensure_ascii=True)},
            ]}
    connection = HTTPConnection("127.0.0.1", args.port, timeout=120)
    try:
        connection.request("POST", "/v1/chat/completions", json.dumps(data),
                           {"Content-Type": "application/json"})
        result = connection.getresponse()
        if result.status != 200:
            raise RuntimeError(f"inference failure, HTTP {result.status}")
        choice = json.loads(result.read())["choices"][0]
        if choice["finish_reason"] != "stop":
            raise ValueError("response truncated")
        sys.stdout.buffer.write(choice["message"]["content"].encode())
    finally:
        connection.close()


if __name__ == "__main__":
    main()
