#Помести в одну директорию скрипт и свою конфигурацию.
#Выполнить python3 converter.py config.json result.json
#
#Если необходимо самостоятельно указать порты:
#python3 converter.py config.json result.json \
#    --grpc-port 8443 \
#    --xhttp-port 2053
#
#
#Если конфигурация содержит несколько VLESS TCP inbounds, можно указать, какой именно преобразовывать:
#python3 converter.py config.json result.json \
#    --source-tag Helsinki

import argparse
import copy
import json
import os

from pathlib import Path


def convert(config, grpc_port, xhttp_port, source_tag=None):
    inbounds = config["inbounds"]

    candidates = [
        i for i in inbounds
        if i.get("protocol") == "vless"
        and i.get("streamSettings", {}).get("security") == "reality"
        and i["streamSettings"].get(
            "method", i["streamSettings"].get("network", "tcp")
        ) in ("tcp", "raw")
        and (source_tag is None or i.get("tag") == source_tag)
    ]

    if len(candidates) != 1:
        raise ValueError("Expected exactly one source inbound")

    source = candidates[0]

    used_ports = {str(i.get("port")) for i in inbounds}
    used_tags = {i.get("tag") for i in inbounds}

    transports = (
        ("GRPC", grpc_port, "grpc", {
            "serviceName": "grpc",
            "multiMode": False
        }),
        ("XHTTP", xhttp_port, "xhttp", {
            "path": "/xhttp",
            "mode": "auto"
        })
    )

    for suffix, port, transport, options in transports:
        tag = f"{source['tag']}-{suffix}"

        if not 1 <= port <= 65535 or str(port) in used_ports:
            raise ValueError(f"Invalid or occupied port: {port}")

        if tag in used_tags:
            raise ValueError(f"Duplicate inbound tag: {tag}")

        new = copy.deepcopy(source)
        new.update(tag=tag, port=port)

        stream = new["streamSettings"]

        for field in (
            "method", "tcpSettings", "rawSettings",
            "grpcSettings", "xhttpSettings", "splithttpSettings"
        ):
            stream.pop(field, None)

        stream["network"] = transport
        stream[f"{transport}Settings"] = options

        new["settings"].pop("flow", None)

        for client in new["settings"].get("clients", []):
            client.pop("flow", None)

        inbounds.append(new)
        used_ports.add(str(port))
        used_tags.add(tag)

    return config


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--grpc-port", type=int, default=8443)
    parser.add_argument("--xhttp-port", type=int, default=2053)
    parser.add_argument("--source-tag")

    args = parser.parse_args()

    config = json.loads(args.input.read_text(encoding="utf-8"))

    result = convert(
        config,
        args.grpc_port,
        args.xhttp_port,
        args.source_tag
    )

    fd = os.open(
        args.output,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o600
    )

    with os.fdopen(fd, "w", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")

    print(f"Created: {args.output}")


if __name__ == "__main__":
    main()
