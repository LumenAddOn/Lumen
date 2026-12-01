"""The Phone remote's view of this computer's network: which private IPv4 addresses could reach a phone.

Reads the interfaces through Qt (QNetworkInterface) and asks the system which address it would use to
reach a home router (a UDP socket "connected" to 192.168.0.1; no packet is sent). The choice itself is
pure and lives in phone_proto.candidates().
"""

from __future__ import annotations

import socket

from . import phone_proto


def route_ip() -> str:
    """The local address the system would use toward 192.168.0.1 ("" if none). Sends nothing."""
    s = None
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.168.0.1", 9))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        if s is not None:
            try:
                s.close()
            except OSError:
                pass


def interfaces() -> list:
    """Every interface as a plain dict for phone_proto.candidates()."""
    from PyQt6.QtNetwork import QAbstractSocket, QNetworkInterface   # (aqt.qt doesn't re-export QtNetwork)

    out = []
    for i in QNetworkInterface.allInterfaces():
        try:
            fl = i.flags()
            F = QNetworkInterface.InterfaceFlag
            kind = None
            try:   # Qt 6.2+
                T = QNetworkInterface.InterfaceType
                t = i.type()
                if t in (T.Wifi, T.Ieee80211):
                    kind = "wifi"
                elif t == T.Ethernet:
                    kind = "ethernet"
                elif t not in (T.Unknown,):
                    kind = "other"
            except Exception:  # noqa: BLE001
                kind = None
            ips = []
            for e in i.addressEntries():
                ip = e.ip()
                try:
                    if ip.protocol() != QAbstractSocket.NetworkLayerProtocol.IPv4Protocol:
                        continue
                except Exception:  # noqa: BLE001
                    if ":" in ip.toString():
                        continue
                ips.append(ip.toString())
            out.append({"name": i.name(), "human": i.humanReadableName(), "kind": kind,
                        "up": bool(fl & F.IsUp), "running": bool(fl & F.IsRunning),
                        "loopback": bool(fl & F.IsLoopBack), "p2p": bool(fl & F.IsPointToPoint), "ips": ips})
        except Exception:  # noqa: BLE001
            continue
    return out


def candidates() -> list:
    try:
        return phone_proto.candidates(interfaces(), route_ip())
    except Exception:  # noqa: BLE001
        return []
