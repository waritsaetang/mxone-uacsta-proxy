from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from csta.csta_proxy import ProxyConfig, UaCstaProxy


def main() -> None:
    parser = argparse.ArgumentParser(description="Transparent MX-ONE uaCSTA TCP proxy")
    parser.add_argument("upstream_host", help="MX-ONE CSTA server hostname or IP")
    parser.add_argument("--upstream-port", type=int, default=8882)
    parser.add_argument("--listen-host", default="127.0.0.1")
    parser.add_argument("--listen-port", type=int, default=8882)
    parser.add_argument(
        "--max-packet-length",
        type=int,
        default=1024 * 1024,
        help="maximum accepted uaCSTA packet size in bytes",
    )
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    config = ProxyConfig(
        upstream_host=args.upstream_host,
        upstream_port=args.upstream_port,
        listen_host=args.listen_host,
        listen_port=args.listen_port,
        max_packet_length=args.max_packet_length,
    )
    proxy = UaCstaProxy(config)
    try:
        asyncio.run(proxy.serve_forever())
    except KeyboardInterrupt:
        logging.getLogger(__name__).info("stopping uaCSTA proxy")


if __name__ == "__main__":
    main()
