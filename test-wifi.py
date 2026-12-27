"""Replay the ZenUI association sequence against a private local test socket."""
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time


def test_association():
    with tempfile.TemporaryDirectory(dir="/tmp") as directory:
        server = directory + "/wlan0"
        source = Path(__file__).with_name("wifi-control.py").read_text()
        source = source.replace("/var/run/wpa_supplicant/wlan0", server)
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.settimeout(2)
            sock.bind(directory + "/client")

            def request(command):
                sock.sendto(command.encode(), server)
                return sock.recv(2000).decode()

            proc = subprocess.Popen([sys.executable, "-c", source])
            try:
                for _ in range(100):
                    if Path(server).exists():
                        break
                    time.sleep(.02)
                assert request("ATTACH") == "OK\n"
                assert request("ENABLE_NETWORK all") == "OK\n"
                assert b"EVENT-CONNECTED" in sock.recv(1000)
                for command in ("SAVE_CONFIG", "LIST_NETWORKS", "GET_NETWORK 0 id_str",
                                "DISABLE_NETWORK 0", "SAVE_CONFIG"):
                    request(command)
                assert "COMPLETED" in request("STATUS")
                assert "ssid=QC-QEMU" in request("BSS 0")
                assert "FAIL" in request("BSS 1")
                assert "OK" in request("DISCONNECT")
                assert b"EVENT-DISCONNECTED" in sock.recv(1000)
                assert "DISCONNECTED" in request("STATUS")
                request("TERMINATE")
                assert proc.wait(3) == 0
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait()


if __name__ == "__main__":
    test_association()
