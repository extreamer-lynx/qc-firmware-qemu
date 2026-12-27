"""Minimal local wpa_ctrl peer for the single virtual QEMU access point."""
from __future__ import print_function
import os
import socket
import time

path = '/var/run/wpa_supplicant/wlan0'
mac = '02:00:00:00:00:01'
ssid = 'QC-QEMU'
sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
sock.bind(path)
clients = set()
connected = False
enabled = True
settings = {'ssid': '"QC-QEMU"', 'key_mgmt': 'NONE', 'priority': '1',
            'id_str': '"QC-QEMU"'}


def event(msg):
    for client in list(clients):
        try:
            sock.sendto(('<3>CTRL-EVENT-' + msg + '\n').encode(), client)
        except socket.error:
            clients.discard(client)


try:
    while True:
        raw, addr = sock.recvfrom(4096)
        args = raw.decode().strip().split()
        if not args:
            continue
        cmd = args[0]
        print('[qc-wifi] ' + cmd)
        reply = 'OK\n'
        if cmd == 'ATTACH':
            clients.add(addr)
        elif cmd == 'DETACH':
            clients.discard(addr)
        elif cmd == 'PING':
            reply = 'PONG\n'
        elif cmd == 'BSS':
            reply = ('id=0\nbssid=%s\nfreq=2412\nlevel=-38\nflags=[ESS]\nssid=%s\n' %
                     (mac, ssid)) if args[1:] == ['0'] else 'FAIL\n'
        elif cmd == 'LIST_NETWORKS':
            reply = 'network id / ssid / bssid / flags\n0\tQC-QEMU\tany\t%s\n' % (
                '[CURRENT]' if connected else '' if enabled else '[DISABLED]')
        elif cmd == 'GET_NETWORK':
            reply = settings.get(args[-1], 'FAIL') + '\n'
        elif cmd == 'ADD_NETWORK':
            reply = '0\n'
        elif cmd == 'STATUS':
            reply = 'wpa_state=COMPLETED\nssid=QC-QEMU\nid=0\nbssid=%s\n' % mac if connected else 'wpa_state=DISCONNECTED\n'
        elif cmd not in ('SCAN','ENABLE_NETWORK','SELECT_NETWORK','RECONNECT','REASSOCIATE',
                         'DISABLE_NETWORK','DISCONNECT','SET_NETWORK','SAVE_CONFIG','TERMINATE',
                         'RECONFIGURE','REMOVE_NETWORK','SET'):
            reply = 'UNKNOWN COMMAND\n'
        sock.sendto(reply.encode(), addr)
        if cmd == 'TERMINATE':
            event('TERMINATING - signal 15 received')
            break
        # ZenUI changes auto-join flags just after association. Keep the
        # active virtual link until DISCONNECT, removal or termination.
        if cmd == 'DISABLE_NETWORK' and args[1:] in (['0'], ['all']):
            enabled = False
        if cmd == 'DISCONNECT' or (cmd == 'REMOVE_NETWORK' and args[1:] in (['0'], ['all'])):
            enabled = False
            if connected:
                event('DISCONNECTED bssid=%s reason=3 locally_generated=1' % mac)
            connected = False
        if cmd in ('ENABLE_NETWORK','SELECT_NETWORK','RECONNECT','REASSOCIATE'):
            enabled = True
        if cmd == 'SCAN':
            event('SCAN-STARTED ')
            time.sleep(.1)
            event('SCAN-RESULTS ')
        if enabled and not connected and cmd in ('SCAN','ENABLE_NETWORK','SELECT_NETWORK','RECONNECT','REASSOCIATE'):
            time.sleep(.2)
            connected = True
            event('CONNECTED - Connection to %s completed [id=0 id_str=QC-QEMU]' % mac)
finally:
    sock.close()
    os.unlink(path)
