#!/usr/bin/env python3
from src.mxone_csta_proxy.client import CstaClient

HOST = "192.168.9.19"
PORT = 8882
TARGET_TRUNK = "3010010001"

def main():
    c = CstaClient(HOST, PORT, invoke_start=17)
    c.connect()
    try:
        c.get_switching_devices("00000")
        c.system_register()
        c.request_system_status("0")
        c.monitor_start(TARGET_TRUNK)
        print("\nWaiting for events...")
        while True:
            pkt = c.transport.recv_packet()
            print("\n========== EVENT ==========")
            print(pkt.xml)
    finally:
        c.close()

if __name__ == "__main__":
    main()
