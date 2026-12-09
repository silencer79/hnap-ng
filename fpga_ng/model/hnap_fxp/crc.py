"""
crc.py - Golden-Model von Descrambler, CRC-Prüfung und DLCTRL-Auswertung (AP-M2), normativ für
rtl/hnap_descr_crc.v (AP-23). Nur Ganzzahlen.

CRC der Referenz (L/src/fec/src/crc.c:251-293): 32-bit-Register, Start ~0, Polynom bitgespiegelt
(CRC8 0x07 -> 0xE0, CRC16 0x8005 -> 0xA001), Schluss-XOR ~0, Ergebnis auf 8 bzw. 16 Bit maskiert. Kein
Standard-CRC: die oberen Einsen des 32-bit-Registers laufen in die Nutzbits nach (D04 §6.7).
Prüfwerte: CRC8("123456789") = 0x23, CRC16 = 0xB4D3; CRC8(00) = 0xCF, CRC16(00) = 0x4040.

Lage im Kanal (H/mac/mac_channels.c:108-137): Datenslot: CRC16 über die ersten len-2 Bytes, Big-Endian in
den letzten zwei Bytes. Steuerkanäle (DLCTRL 6, Sync-Info/ULCTRL/RACH 3 Bytes): CRC8 im letzten Byte.
Descrambler (L/src/random/src/scramble.c:33-60): XOR mit B4 6A 8B C5, periodisch ab Byte 0; nur DLCTRL
und Sync-Info, über den ganzen Block inklusive CRC (H/phy/phy_ue.c:201,339).
"""

CRC_POLY_REV = {8: 0xE0, 16: 0xA001}
SCRAMBLE_MASK = (0xB4, 0x6A, 0x8B, 0xC5)       # L/include/liquid.internal.h:1830-1833
USER_BROADCAST = 1                              # H/mac/mac_config.h:54
NOT_ASSIGNED, UE_ASSIGNED, BRCST_ASSIGNED = 0, 1, 2     # H/phy/phy_ue.h:29


def crc_step(key, byte, bits):
    """Ein Byte in das 32-bit-Register schieben."""
    poly = CRC_POLY_REV[bits]
    key ^= byte
    for _ in range(8):
        key = (key >> 1) ^ (poly if key & 1 else 0)
    return key


def crc_liquid(msg, bits):
    key = 0xFFFFFFFF
    for b in msg:
        key = crc_step(key, b, bits)
    return (~key) & ((1 << bits) - 1)


def crc8(msg):
    return crc_liquid(msg, 8)


def crc16(msg):
    return crc_liquid(msg, 16)


def descramble(data):
    return [b ^ SCRAMBLE_MASK[i % 4] for i, b in enumerate(data)]


def check_data(data):
    """Datenslot: CRC16 Big-Endian in den letzten zwei Bytes -> crc_ok."""
    return crc16(data[:-2]) == ((data[-2] << 8) | data[-1])


def check_ctrl(data):
    """Steuerkanal: CRC8 im letzten Byte -> crc_ok."""
    return crc8(data[:-1]) == data[-1]


def parse_dlctrl(plain, crc_ok, userid):
    """DLCTRL-Auswertung des UE (H/phy/phy_ue.c:203-239). plain = 6 entscrambelte Bytes.
    Byte = slot[2i] | slot[2i+1] << 4 (D09 §10 Nr. 6). Bei CRC-Fehler gelten alle Nibbles als 0.
    Rückgabe: (dl[4], ul[4], ulctrl[2]); dl: 0 nichts, 1 eigener Slot, 2 Broadcast; ul/ulctrl: 0/1.
    Wie in der Referenz gewinnt Broadcast (Nibble 1) vor der eigenen Nutzernummer."""
    b = list(plain[:5]) if crc_ok else [0] * 5
    nib = []
    for x in b:
        nib += [x & 0xF, x >> 4]
    dl = []
    for v in nib[0:4]:
        a = UE_ASSIGNED if v == userid else NOT_ASSIGNED
        if v == USER_BROADCAST:
            a = BRCST_ASSIGNED
        dl.append(a)
    ul = [UE_ASSIGNED if v == userid else NOT_ASSIGNED for v in nib[4:8]]
    uc = [UE_ASSIGNED if v == userid else NOT_ASSIGNED for v in nib[8:10]]
    return dl, ul, uc


def dlctrl_nibbles(plain):
    """Die 10 Nibbles eines DLCTRL: dd0..3, ud0..3, uc0..1 (Format dl_assign.txt)."""
    nib = []
    for x in plain[:5]:
        nib += [x & 0xF, x >> 4]
    return nib
