#!/usr/bin/env python3
"""Extracteur / décodeur de conteneurs DocBox *.xdf (magic 'xdf4' ou 'xdf5ebt').

Usage : python xdf_extract.py fichier.xdf [dossier_sortie]

Disposition du conteneur XDF4 (little-endian), vérifiée sur 3 .xdf + le cache DocBox :
  0x00  "xdf4" | u32 nb_entrées | u32 version(=4) | zéros jusqu'à 0x39
  0x39  table, par entrée : u32 flags | u32 A | u32 B | u32 crc32 | u64 FILETIME | nom\\0
  puis 4 octets (u32, rôle non élucidé), puis les entrées contiguës :
        [1 octet méthode][données]            (taille totale = A)
        méthode 0x01 : LZMA « alone » sans taille (props 5D 00 00 00 01) -> docSrc.xml
        méthode 0xFF : données stockées = fichier .ebt identique à celui du cache DocBox
  puis un trailer (~938 o : 0x00 + chaîne type base64 à alphabet permuté + pied "2q0S").
CRC de la table : CRC32 du XML décompressé (docSrc.xml) ou du fichier .ebt complet.

Fichier .ebt : [8 o "YBD"+ver+0000 (h.ebt seulement)] + 32 o (hash/sel, non élucidé)
               + flux zlib (78 9C / 78 DA).  h.ebt décompressé = SWF « FWS » v9 (polices) ;
               pages décompressées = fragments SWF (formes/texte), non rendus ici.
"""
import datetime
import lzma
import os
import struct
import sys
import zlib

HDR = 0x39


def filetime(v):
    try:
        return (datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=v // 10)).isoformat()
    except OverflowError:
        return hex(v)


def parse(data):
    if data[:4] == b"xdf4":
        count, version = struct.unpack_from("<II", data, 4)
        pos = HDR
    elif data.startswith(b"xdf5ebt\0"):
        # L'identifiant et les métadonnées ont chacun une longueur variable.
        try:
            base = 16 + struct.unpack_from("<I", data, 8)[0]
            count, version = struct.unpack_from("<II", data, base)
            pos = base + HDR
            pos += struct.unpack_from("<I", data, pos - 4)[0]
        except struct.error as exc:
            raise ValueError("en-tête XDF5 tronqué") from exc
        if version != 5 or pos + 4 > len(data):
            raise ValueError("en-tête XDF5 invalide")
    else:
        raise ValueError("signature XDF inconnue")
    entries = []
    for _ in range(count):
        flags, packed, size, crc, ft = struct.unpack_from("<IIIIQ", data, pos)
        end = data.index(b"\0", pos + 24)
        entries.append(dict(flags=flags, packed=packed, size=size, crc=crc, ft=ft,
                            name=data[pos + 24:end].decode("utf-8", "replace")))
        pos = end + 1
    gap = data[pos:pos + 4]
    pos += 4
    for e in entries:
        e["method"] = data[pos]
        e["blob"] = data[pos + 1:pos + e["packed"]]
        pos += e["packed"]
    return version, gap, entries, data[pos:]


def decode(e):
    """Retourne (octets, crc_ok)."""
    if e["method"] == 0x01:
        b = e["blob"]
        out = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE).decompress(
            b[:5] + struct.pack("<Q", 0xFFFFFFFFFFFFFFFF) + b[5:])
    elif e["method"] == 0xFF:
        out = e["blob"]
    else:
        raise ValueError(f"méthode inconnue {e['method']:#x} pour {e['name']}")
    return out, (zlib.crc32(out) & 0xFFFFFFFF) == e["crc"] if e["method"] == 0xFF else \
        (zlib.crc32(out) & 0xFFFFFFFF) == e["crc"]


def _zlib_start(z):
    """2 si le flux commence par un en-tête zlib valide, sinon 0 (deflate brut)."""
    return 2 if len(z) >= 2 and (z[0] & 0x0F) == 8 and ((z[0] << 8) | z[1]) % 31 == 0 else 0


def unwrap_ebt_ex(blob):
    """Décompresse un fichier .ebt de façon tolérante. Retourne (données, état).

    état : 'ok'        flux zlib parfait
           'checksum'  flux deflate complet mais somme de contrôle Adler32 invalide (cas vu dans
                       certains .xdf : page stockée en LZMA avec un en-tête/trailer altéré)
           'tronqué'   flux interrompu : on garde ce qui a pu être décodé
    Lève ValueError si rien n'est exploitable."""
    off = 40 if blob[:3] == b"YBD" else 32
    z = blob[off:]
    try:
        return zlib.decompress(z), "ok"
    except zlib.error:
        pass
    do = zlib.decompressobj(-15)           # deflate brut : ignore l'en-tête et l'Adler32
    out = bytearray()
    try:
        for i in range(_zlib_start(z), len(z), 512):
            out += do.decompress(z[i:i + 512])
            if do.eof:
                break
    except zlib.error:
        pass
    if not out:
        raise ValueError("flux zlib illisible")
    return bytes(out), ("checksum" if do.eof else "tronqué")


def unwrap_ebt(blob):
    """Décompresse un fichier .ebt (cache DocBox ou entrée .xdf), en tolérant un checksum invalide."""
    return unwrap_ebt_ex(blob)[0]


def extract_xdf(src, out, log=print):
    """Extrait un .xdf dans le dossier `out` : docSrc.xml, .ebt d'origine, .swf/.bin décompressés.

    Ne s'arrête jamais sur une entrée abîmée : l'anomalie est signalée (⚠) et l'extraction continue.
    Retourne dict(entries, warnings, errors)."""
    version, gap, entries, trailer = parse(open(src, "rb").read())
    os.makedirs(out, exist_ok=True)
    log(f"{src}: version={version}, {len(entries)} entrée(s), u32={gap.hex()}, trailer={len(trailer)} o")
    warnings = errors = 0
    for e in entries:
        try:
            data, ok = decode(e)
        except Exception as ex:
            errors += 1
            log(f"  {e['name']:<28} ERREUR de décodage ({ex}) -> entrée ignorée")
            continue
        rel = e["name"].replace("\\", os.sep)
        dst = os.path.join(out, rel)
        os.makedirs(os.path.dirname(dst) or out, exist_ok=True)
        open(dst, "wb").write(data)
        notes = []
        if not ok:
            notes.append("CRC du conteneur invalide (données altérées dans le .xdf)")
        extra = ""
        if rel.endswith(".ebt"):
            try:
                dec, st = unwrap_ebt_ex(data)
                ext = ".swf" if dec[:3] == b"FWS" else ".bin"
                open(dst + ext, "wb").write(dec)
                extra = f" -> {len(dec)} o décompressés ({ext})"
                if st != "ok":
                    notes.append(f"zlib : {st} (contenu décodé tout de même)")
            except Exception as ex:
                notes.append(f"ebt illisible ({ex})")
        if notes:
            warnings += 1
        log(f"  {e['name']:<28} méthode={e['method']:#04x} {len(data):>7} o crc={'OK' if ok else 'KO'} "
            f"{filetime(e['ft'])}{extra}" + ("".join(f"\n      ⚠ {n}" for n in notes)))
    open(os.path.join(out, "_trailer.bin"), "wb").write(trailer)
    log(f"Terminé : {len(entries) - errors} entrée(s) extraite(s), {warnings} avertissement(s), {errors} erreur(s).")
    return dict(entries=len(entries), warnings=warnings, errors=errors)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    src = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.splitext(src)[0] + "_xdf"
    extract_xdf(src, out)


if __name__ == "__main__":
    main()
