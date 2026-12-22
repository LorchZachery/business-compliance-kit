#!/usr/bin/env python3
"""Signing-certificate fingerprints (SHA-256 and SHA-1) and package name from an APK, AAB or certificate.

Android developer verification registers a package name together with the SHA-256
fingerprint of the certificate that signs the APKs users install. This tool reads that
fingerprint straight from the file, in the colon-separated uppercase form that Play Console
and the Android Developer Console show, plus the lowercase form the Android Developer ID
Status API takes.

Supported inputs:
  .apk  APK Signature Scheme v2 / v3 / v3.1 blocks, and v1 (JAR) META-INF/*.RSA|*.EC|*.DSA.
        Also the package name, versionCode and versionName from the binary AndroidManifest.xml,
        and any proof-of-rotation lineage (v3).
  .aab  The JAR signature in META-INF (this is usually the UPLOAD key, not the key users see
        when Google Play App Signing is on), and the package name from the proto manifest.
  .pem / .crt / .cer / .der   An X.509 certificate.
  .jks / .keystore / .p12 / .pfx / .bks   Not parsed. The exact keytool command is printed
        instead, because reading a keystore needs its password and this tool never handles
        passwords or private keys.

Python 3.9+ standard library only. Reads files; never writes or uploads anything.

Examples:
  python3 cert_fingerprint.py app-release.apk
  python3 cert_fingerprint.py app-release.aab --json
  python3 cert_fingerprint.py upload_cert.pem
  python3 cert_fingerprint.py release.jks --alias upload
"""
import argparse
import base64
import binascii
import datetime
import hashlib
import json
import os
import re
import shlex
import struct
import sys
import zipfile
import zlib

APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
BLOCK_IDS = {
    0x7109871A: "v2",
    0xF05368C0: "v3",
    0x1B93AD61: "v3.1",
}
SOURCE_STAMP_IDS = {0x6DFF800D, 0x2B09189E}
V3_LINEAGE_ATTR_ID = 0x3BA06F8C
KEYSTORE_EXTS = (".jks", ".keystore", ".p12", ".pfx", ".bks", ".ks")
PKCS7_EXTS = (".rsa", ".dsa", ".ec", ".p7b", ".p7c", ".p7s")
CERT_EXTS = (".pem", ".crt", ".cer", ".der") + PKCS7_EXTS
DEBUG_SUBJECT = {"CN=Android Debug", "O=Android", "C=US"}



def _oid(arcs):
    """ASN.1 object identifier written with spaces between its arcs, returned in the usual dotted form."""
    return arcs.replace(" ", ".")


OID_NAMES = {
    _oid("2 5 4 3"): "CN", _oid("2 5 4 6"): "C", _oid("2 5 4 7"): "L", _oid("2 5 4 8"): "ST",
    _oid("2 5 4 10"): "O", _oid("2 5 4 11"): "OU", _oid("1 2 840 113549 1 9 1"): "E",
}
PKCS7_SIGNED_DATA = _oid("1 2 840 113549 1 7 2")
KEY_ALGS = {
    _oid("1 2 840 113549 1 1 1"): "RSA",
    _oid("1 2 840 10045 2 1"): "EC",
    _oid("1 2 840 10040 4 1"): "DSA",
    _oid("1 3 101 112"): "Ed25519",
}


class FormatError(Exception):
    pass


# ---------------------------------------------------------------- DER (minimal)

MAX_DER_DEPTH = 64
MAX_MANIFEST = 8 * 1024 * 1024        # uncompressed AndroidManifest.xml cap
MAX_SIGNATURE_FILE = 1024 * 1024      # META-INF/*.RSA|DSA|EC cap
MAX_SIGNING_BLOCK = 64 * 1024 * 1024  # APK Signing Block cap
MAX_CERT_FILE = 4 * 1024 * 1024       # standalone certificate file cap


def der_header(buf, off, depth=0):
    """Return (tag, value_start, value_end, next) for the TLV at off. Supports BER indefinite length."""
    if depth > MAX_DER_DEPTH:
        raise FormatError("DER nesting deeper than %d levels" % MAX_DER_DEPTH)
    if off + 2 > len(buf):
        raise FormatError("truncated DER")
    tag = buf[off]
    first = buf[off + 1]
    pos = off + 2
    if first < 0x80:
        length = first
    elif first == 0x80:  # indefinite (BER); find the end by walking children
        end = pos
        while True:
            if buf[end:end + 2] == b"\x00\x00":
                return tag, pos, end, end + 2
            _, _, _, nxt = der_header(buf, end, depth + 1)
            end = nxt
    else:
        n = first & 0x7F
        if n > 4 or pos + n > len(buf):
            raise FormatError("bad DER length")
        length = int.from_bytes(buf[pos:pos + n], "big")
        pos += n
    if pos + length > len(buf):
        raise FormatError("truncated DER value")
    return tag, pos, pos + length, pos + length


def der_children(buf, start, end):
    out = []
    off = start
    while off < end:
        if buf[off:off + 2] == b"\x00\x00":
            break
        tag, vs, ve, nxt = der_header(buf, off)
        out.append((tag, vs, ve, off, nxt))
        off = nxt
    return out


def decode_oid(b):
    if not b:
        return ""
    first = b[0]
    parts = [str(min(first // 40, 2)), str(first - 40 * min(first // 40, 2))]
    val = 0
    for byte in b[1:]:
        val = (val << 7) | (byte & 0x7F)
        if not byte & 0x80:
            parts.append(str(val))
            val = 0
    return ".".join(parts)


def decode_name(buf, vs, ve):
    parts = []
    for tag, s, e, _, _ in der_children(buf, vs, ve):  # SET
        for t2, s2, e2, _, _ in der_children(buf, s, e):  # SEQ
            kids = der_children(buf, s2, e2)
            if len(kids) < 2:
                continue
            oid = decode_oid(buf[kids[0][1]:kids[0][2]])
            vtag, vvs, vve = kids[1][0], kids[1][1], kids[1][2]
            raw = buf[vvs:vve]
            if vtag == 0x1E:  # BMPString
                val = raw.decode("utf-16-be", "replace")
            else:
                val = raw.decode("utf-8", "replace")
            parts.append("%s=%s" % (OID_NAMES.get(oid, oid), val))
    return ",".join(reversed(parts))  # most specific first, as keytool and apksigner print it


def decode_time(tag, raw):
    s = raw.decode("ascii", "replace")
    try:
        if tag == 0x17:  # UTCTime YYMMDDHHMMSSZ
            yy = int(s[0:2])
            year = 1900 + yy if yy >= 50 else 2000 + yy
            return "%04d-%s-%s" % (year, s[2:4], s[4:6])
        return "%s-%s-%s" % (s[0:4], s[4:6], s[6:8])
    except ValueError:
        return s


def parse_certificate(der):
    """Parse the parts of an X.509 certificate we report. der is the full Certificate TLV."""
    tag, vs, ve, _ = der_header(der, 0)
    if tag != 0x30:
        raise FormatError("not a certificate")
    top = der_children(der, vs, ve)
    if len(top) < 3:
        raise FormatError("not a certificate")
    tbs = der_children(der, top[0][1], top[0][2])
    i = 0
    if tbs and tbs[0][0] == 0xA0:  # [0] version
        i = 1
    if len(tbs) < i + 6:
        raise FormatError("short TBSCertificate")
    serial = der[tbs[i][1]:tbs[i][2]]
    issuer = decode_name(der, tbs[i + 2][1], tbs[i + 2][2])
    validity = der_children(der, tbs[i + 3][1], tbs[i + 3][2])
    subject = decode_name(der, tbs[i + 4][1], tbs[i + 4][2])
    spki = der_children(der, tbs[i + 5][1], tbs[i + 5][2])
    alg = der_children(der, spki[0][1], spki[0][2])
    key_oid = decode_oid(der[alg[0][1]:alg[0][2]])
    key_alg = KEY_ALGS.get(key_oid, key_oid)
    key_bits = None
    if key_alg == "RSA":
        try:
            bits = der[spki[1][1] + 1:spki[1][2]]  # skip unused-bits byte
            _, ks, ke, _ = der_header(bits, 0)
            n = der_children(bits, ks, ke)[0]
            key_bits = int.from_bytes(bits[n[1]:n[2]], "big").bit_length()
        except (FormatError, IndexError):
            key_bits = None
    elif key_alg == "EC" and len(alg) > 1:
        curve = decode_oid(der[alg[1][1]:alg[1][2]])
        key_bits = {_oid("1 2 840 10045 3 1 7"): 256, _oid("1 3 132 0 34"): 384, _oid("1 3 132 0 35"): 521}.get(curve)
    return {
        "subject": subject,
        "issuer": issuer,
        "serial_hex": serial.hex(),
        "valid_from": decode_time(validity[0][0], der[validity[0][1]:validity[0][2]]),
        "valid_until": decode_time(validity[1][0], der[validity[1][1]:validity[1][2]]),
        "key_algorithm": key_alg,
        "key_bits": key_bits,
        "_issuer_raw": der[tbs[i + 2][3]:tbs[i + 2][4]],
        "_serial_raw": serial,
    }


def fmt_colon(digest):
    return ":".join("%02X" % b for b in digest)


def cert_record(der, source):
    """Fingerprints plus parsed details for one DER certificate.

    Raises FormatError when the bytes do not parse as an X.509 certificate: a
    fingerprint of bytes that are not a certificate would look right and be wrong.
    """
    try:
        if len(der) < 2 or der[1] == 0x80:
            raise FormatError("not DER (indefinite length)")
        if der_header(der, 0)[3] != len(der):
            raise FormatError("extra bytes after the certificate")
        info = parse_certificate(der)
    except (FormatError, IndexError, ValueError, struct.error) as e:
        raise FormatError("not an X.509 certificate (%s); no fingerprint given" % e)
    rec = {
        "source": source,
        "sha256": fmt_colon(hashlib.sha256(der).digest()),
        "sha256_hex": hashlib.sha256(der).hexdigest(),
        "sha1": fmt_colon(hashlib.sha1(der).digest()),
    }
    for k, v in info.items():
        if not k.startswith("_"):
            rec[k] = v
    rec["is_debug_certificate"] = set(info["subject"].split(",")) == DEBUG_SUBJECT
    return rec


# ---------------------------------------------------------------- PKCS#7 (v1 / AAB)

def pkcs7_certificates(data):
    """Return (list of certificate DER bytes, list of indexes of signer certificates)."""
    tag, vs, ve, _ = der_header(data, 0)
    if tag != 0x30:
        raise FormatError("not PKCS#7")
    ci = der_children(data, vs, ve)
    if len(ci) < 2 or decode_oid(data[ci[0][1]:ci[0][2]]) != PKCS7_SIGNED_DATA:
        raise FormatError("not PKCS#7 SignedData")
    explicit = der_children(data, ci[1][1], ci[1][2])
    sd = der_children(data, explicit[0][1], explicit[0][2])
    certs, signer_ids = [], []
    for tag, s, e, start, nxt in sd:
        if tag == 0xA0:  # [0] IMPLICIT certificates
            for t2, s2, e2, st2, nx2 in der_children(data, s, e):
                if t2 == 0x30:
                    certs.append(bytes(data[st2:nx2]))
        elif tag == 0x31 and sd.index((tag, s, e, start, nxt)) == len(sd) - 1:  # signerInfos
            for t2, s2, e2, _, _ in der_children(data, s, e):
                si = der_children(data, s2, e2)
                if len(si) > 1 and si[1][0] == 0x30:
                    ias = der_children(data, si[1][1], si[1][2])
                    if len(ias) == 2:
                        signer_ids.append((bytes(data[ias[0][3]:ias[0][4]]), bytes(data[ias[1][1]:ias[1][2]])))
    signer_idx = []
    for idx, c in enumerate(certs):
        try:
            info = parse_certificate(c)
        except (FormatError, IndexError):
            continue
        if (info["_issuer_raw"], info["_serial_raw"]) in signer_ids:
            signer_idx.append(idx)
    if not signer_idx and certs:
        signer_idx = [0]
    return certs, signer_idx


def is_pkcs7(data):
    """True when the bytes look like a PKCS#7 / CMS SignedData ContentInfo."""
    try:
        tag, vs, ve, _ = der_header(data, 0)
        if tag != 0x30:
            return False
        ci = der_children(data, vs, ve)
        return bool(ci) and ci[0][0] == 0x06 and decode_oid(data[ci[0][1]:ci[0][2]]) == PKCS7_SIGNED_DATA
    except (FormatError, IndexError, ValueError, struct.error):
        return False


def read_member(zf, name, cap):
    """Read one ZIP entry, refusing entries whose declared or actual size exceeds cap (zip bombs)."""
    info = zf.getinfo(name)  # KeyError when missing
    if info.file_size > cap:
        raise FormatError("%s is %d bytes uncompressed, over the %d-byte limit; not read"
                          % (name, info.file_size, cap))
    with zf.open(info) as fh:
        data = fh.read(cap + 1)
    if len(data) > cap:
        raise FormatError("%s is over the %d-byte limit; not read" % (name, cap))
    return data


def v1_signatures(zf):
    out = []
    for name in sorted(zf.namelist()):
        up = name.upper()
        if up.startswith("META-INF/") and up.count("/") == 1 and up.endswith((".RSA", ".DSA", ".EC")):
            try:
                certs, signers = pkcs7_certificates(read_member(zf, name, MAX_SIGNATURE_FILE))
            except (FormatError, IndexError, ValueError, struct.error, zipfile.BadZipFile,
                    NotImplementedError, RuntimeError, OSError, EOFError, zlib.error) as e:
                out.append({"file": name, "error": str(e), "certificates": []})
                continue
            out.append({"file": name, "certificates": [c for i, c in enumerate(certs) if i in signers],
                        "chain_extra": len(certs) - len(signers)})
    return out


# ---------------------------------------------------------------- APK Signing Block (v2/v3)

def find_eocd(data, base=0, total=None):
    """Offset of the ZIP end-of-central-directory record. data is the file tail starting at base."""
    if total is None:
        total = base + len(data)
    idx = data.rfind(b"PK\x05\x06")
    while idx != -1:
        if idx + 22 <= len(data):
            comment_len = struct.unpack_from("<H", data, idx + 20)[0]
            if base + idx + 22 + comment_len == total:
                return base + idx
        idx = data.rfind(b"PK\x05\x06", 0, idx)
    raise FormatError("ZIP end of central directory not found")


def find_signing_block(src):
    """Return dict {block_id: value_bytes} or {} if the APK has no APK Signing Block.

    src is bytes or a seekable binary file. Only the file tail and the signing block are read,
    never the whole APK.
    """
    if isinstance(src, (bytes, bytearray)):
        import io
        src = io.BytesIO(bytes(src))
    src.seek(0, 2)
    total = src.tell()
    tail_len = min(total, 65535 + 22)
    src.seek(total - tail_len)
    eocd = find_eocd(src.read(tail_len), total - tail_len, total)
    src.seek(eocd + 16)
    cd_offset = struct.unpack("<I", src.read(4))[0]
    if cd_offset < 32 or cd_offset > eocd:
        return {}
    src.seek(cd_offset - 24)
    footer = src.read(24)
    if footer[8:] != APK_SIG_BLOCK_MAGIC:
        return {}
    size_footer = struct.unpack_from("<Q", footer, 0)[0]
    if size_footer > MAX_SIGNING_BLOCK:
        raise FormatError("APK Signing Block claims %d bytes, over the %d-byte limit" % (size_footer, MAX_SIGNING_BLOCK))
    start = cd_offset - size_footer - 8
    if start < 0 or size_footer < 24:
        raise FormatError("APK Signing Block size out of range")
    src.seek(start)
    data = src.read(size_footer + 8)
    size_header = struct.unpack_from("<Q", data, 0)[0]
    if size_header != size_footer:
        raise FormatError("APK Signing Block header/footer size mismatch")
    pairs = {}
    off = 8
    end = len(data) - 24
    while off < end:
        if off + 12 > end:
            raise FormatError("truncated ID-value pair")
        plen = struct.unpack_from("<Q", data, off)[0]
        if plen < 4 or off + 8 + plen > end:
            raise FormatError("bad ID-value pair length")
        pid = struct.unpack_from("<I", data, off + 8)[0]
        pairs[pid] = data[off + 12:off + 8 + plen]
        off += 8 + plen
    return pairs


def _lp(buf, off):
    """Read a uint32 length-prefixed slice. Returns (slice, next_offset)."""
    if off + 4 > len(buf):
        raise FormatError("truncated length prefix")
    n = struct.unpack_from("<I", buf, off)[0]
    if off + 4 + n > len(buf):
        raise FormatError("length prefix out of range")
    return buf[off + 4:off + 4 + n], off + 4 + n


def _lp_items(buf):
    items, off = [], 0
    while off < len(buf):
        item, off = _lp(buf, off)
        items.append(item)
    return items


def parse_v2v3_block(value, scheme):
    """Parse a v2/v3/v3.1 signature scheme block. Returns list of signers."""
    signers_seq, _ = _lp(value, 0)
    signers = []
    for signer in _lp_items(signers_seq):
        signed_data, off = _lp(signer, 0)
        digests, sd_off = _lp(signed_data, 0)
        certs_seq, sd_off = _lp(signed_data, sd_off)
        certs = [bytes(c) for c in _lp_items(certs_seq)]
        rec = {"scheme": scheme, "certificates": certs, "lineage": []}
        if scheme.startswith("v3"):
            min_sdk, max_sdk = struct.unpack_from("<II", signed_data, sd_off)
            sd_off += 8
            rec["min_sdk"], rec["max_sdk"] = min_sdk, max_sdk
            attrs, sd_off = _lp(signed_data, sd_off)
            for attr in _lp_items(attrs):
                if len(attr) >= 4 and struct.unpack_from("<I", attr, 0)[0] == V3_LINEAGE_ATTR_ID:
                    rec["lineage"] = parse_lineage(attr[4:])
        signers.append(rec)
    return signers


def parse_lineage(buf):
    """Proof-of-rotation lineage: uint32 version, then length-prefixed nodes, oldest first."""
    certs = []
    off = 4
    while off < len(buf):
        node, off = _lp(buf, off)
        signed, _ = _lp(node, 0)
        cert, _ = _lp(signed, 0)
        certs.append(bytes(cert))
    return certs


# ---------------------------------------------------------------- Manifests

def axml_manifest(data):
    """Minimal Android binary XML parser: attributes of the root <manifest> element."""
    if len(data) < 8 or struct.unpack_from("<H", data, 0)[0] != 0x0003:
        raise FormatError("not binary XML")
    header_size = struct.unpack_from("<H", data, 2)[0]
    off = header_size
    strings, resmap = [], []
    while off + 8 <= len(data):
        ctype, chsize, csize = struct.unpack_from("<HHI", data, off)
        if csize < 8:
            raise FormatError("bad chunk size")
        if ctype == 0x0001:
            strings = _axml_strings(data, off, chsize)
        elif ctype == 0x0180:
            if csize > len(data) - off:
                raise FormatError("resource map runs past the end of the file")
            resmap = list(struct.unpack_from("<%dI" % ((csize - chsize) // 4), data, off + chsize))
        elif ctype == 0x0102:
            ext = off + chsize
            name_idx = struct.unpack_from("<I", data, ext + 4)[0]
            attr_start, attr_size, attr_count = struct.unpack_from("<HHH", data, ext + 8)
            name = strings[name_idx] if name_idx < len(strings) else ""
            if name != "manifest":
                raise FormatError("root element is %r, not manifest" % name)
            attrs = {}
            a = ext + attr_start
            for _ in range(attr_count):
                ns, aname, raw, _sz, _r0, dtype, adata = struct.unpack_from("<IIIHBBI", data, a)
                a += attr_size
                key = strings[aname] if aname < len(strings) else ""
                if not key and aname < len(resmap):
                    key = {0x0101021B: "versionCode", 0x0101021C: "versionName"}.get(resmap[aname], "")
                if raw != 0xFFFFFFFF and raw < len(strings):
                    val = strings[raw]
                elif dtype == 0x03 and adata < len(strings):
                    val = strings[adata]
                elif dtype in (0x10, 0x11):
                    val = adata
                else:
                    val = None
                if key:
                    attrs[key] = val
            return attrs
        off += csize
    raise FormatError("no manifest element")


def _axml_strings(data, off, chsize):
    count, _styles, flags, strings_start, _ = struct.unpack_from("<IIIII", data, off + 8)
    utf8 = bool(flags & 0x100)
    if count * 4 > len(data) - off - chsize:
        raise FormatError("string pool count %d does not fit in the file" % count)
    offsets = struct.unpack_from("<%dI" % count, data, off + chsize)
    base = off + strings_start
    out = []
    for so in offsets:
        p = base + so
        if utf8:
            n, p = _len8(data, p)  # utf-16 length (unused)
            n, p = _len8(data, p)
            out.append(data[p:p + n].decode("utf-8", "replace"))
        else:
            n = struct.unpack_from("<H", data, p)[0]
            p += 2
            if n & 0x8000:
                n = ((n & 0x7FFF) << 16) | struct.unpack_from("<H", data, p)[0]
                p += 2
            out.append(data[p:p + 2 * n].decode("utf-16-le", "replace"))
    return out


def _len8(data, p):
    n = data[p]
    if n & 0x80:
        return ((n & 0x7F) << 8) | data[p + 1], p + 2
    return n, p + 1


def _pb_fields(buf):
    """Minimal protobuf wire-format reader: yields (field_number, wire_type, value)."""
    off = 0
    while off < len(buf):
        key, off = _varint(buf, off)
        field, wt = key >> 3, key & 7
        if wt == 0:
            val, off = _varint(buf, off)
        elif wt == 2:
            n, off = _varint(buf, off)
            val = buf[off:off + n]
            off += n
        elif wt == 5:
            val = buf[off:off + 4]
            off += 4
        elif wt == 1:
            val = buf[off:off + 8]
            off += 8
        else:
            raise FormatError("unsupported protobuf wire type %d" % wt)
        yield field, wt, val


def _varint(buf, off):
    result, shift = 0, 0
    while True:
        if off >= len(buf):
            raise FormatError("truncated varint")
        b = buf[off]
        off += 1
        result |= (b & 0x7F) << shift
        if not b & 0x80:
            return result, off
        shift += 7


def proto_manifest(data):
    """Package name etc. from an AAB's proto-format manifest (aapt2 XmlNode)."""
    for field, wt, val in _pb_fields(data):
        if field == 1 and wt == 2:  # XmlNode.element
            name, attrs = None, {}
            for f2, w2, v2 in _pb_fields(val):
                if f2 == 3 and w2 == 2:
                    name = v2.decode("utf-8", "replace")
                elif f2 == 4 and w2 == 2:  # XmlAttribute
                    aname, aval = None, None
                    for f3, w3, v3 in _pb_fields(v2):
                        if f3 == 2 and w3 == 2:
                            aname = v3.decode("utf-8", "replace")
                        elif f3 == 3 and w3 == 2:
                            aval = v3.decode("utf-8", "replace")
                    if aname:
                        attrs[aname] = aval
            if name == "manifest":
                return attrs
    raise FormatError("no manifest element in proto manifest")


# ---------------------------------------------------------------- Inspectors

ZIP_READ_ERRORS = (zipfile.BadZipFile, zipfile.LargeZipFile, NotImplementedError, RuntimeError, EOFError,
                   OSError, ValueError, struct.error, IndexError, KeyError)


def _open_zip(src):
    try:
        return zipfile.ZipFile(src)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, struct.error, ValueError, EOFError, zlib.error,
            NotImplementedError, RuntimeError) as e:
        raise FormatError("not a readable ZIP/APK: %s" % e)


def inspect_apk(path, data=None):
    """Inspect an APK. Reads the signing block by seeking and ZIP entries with size caps, never the whole file."""
    import io
    result = {"file": path, "kind": "apk", "warnings": [], "schemes": [], "signers": []}
    seen = {}

    def add(der, label):
        rec = seen.get(der)
        if rec is None:
            try:
                rec = cert_record(der, label)
            except FormatError as e:
                result["warnings"].append("%s signer certificate skipped: %s" % (label, e))
                return None
            rec["found_in"] = [label]
            seen[der] = rec
            result["signers"].append(rec)
        elif label not in rec["found_in"]:
            rec["found_in"].append(label)
        return rec

    fh = io.BytesIO(data) if data is not None else open(path, "rb")
    with fh:
        try:
            pairs = find_signing_block(fh)
        except (FormatError, struct.error, ValueError, OSError, zlib.error, NotImplementedError, RuntimeError) as e:
            pairs = {}
            result["warnings"].append("APK Signing Block unreadable: %s" % e)
        for bid, scheme in BLOCK_IDS.items():
            if bid in pairs:
                result["schemes"].append(scheme)
                try:
                    for signer in parse_v2v3_block(pairs[bid], scheme):
                        for der in signer["certificates"][:1]:
                            rec = add(der, scheme)
                            if rec is not None and "min_sdk" in signer:
                                rec.setdefault("sdk_ranges", []).append(
                                    "%s: API %d-%s" % (scheme, signer["min_sdk"],
                                                       "max" if signer["max_sdk"] >= 0x7FFFFFFF else signer["max_sdk"]))
                        if signer["lineage"]:
                            lineage = []
                            for c in signer["lineage"]:
                                try:
                                    lineage.append(cert_record(c, "lineage")["sha256"])
                                except FormatError as e:
                                    lineage.append("(unparseable certificate: %s)" % e)
                            result["lineage"] = lineage
                except (FormatError, struct.error, IndexError, ValueError) as e:
                    result["warnings"].append("%s block unreadable: %s" % (scheme, e))
        if pairs and any(k in pairs for k in SOURCE_STAMP_IDS):
            result["source_stamp"] = True
            result["warnings"].append(
                "This APK carries a source stamp. Google Play adds source stamps to APKs it generates (unverified); "
                "if it came from Play, its signer is most likely the Play app signing key.")
        fh.seek(0)
        with _open_zip(fh) as zf:
            names = zf.namelist()
            if "AndroidManifest.xml" not in names and "toc.pb" in names and any(
                    n.startswith("splits/") for n in names):
                raise FormatError("this is an APK set (.apks), not an APK. Extract splits/base-master.apk "
                                  "(or any APK inside) and run this tool on that file.")
            v1 = v1_signatures(zf)
            if v1:
                result["schemes"].insert(0, "v1")
            for sig in v1:
                if sig.get("error"):
                    result["warnings"].append("%s: %s" % (sig["file"], sig["error"]))
                for der in sig["certificates"]:
                    add(der, "v1")
            try:
                attrs = axml_manifest(read_member(zf, "AndroidManifest.xml", MAX_MANIFEST))
                result["package"] = attrs.get("package")
                result["version_code"] = attrs.get("versionCode")
                result["version_name"] = attrs.get("versionName")
            except KeyError:
                result["warnings"].append("No AndroidManifest.xml in the archive, so the package name is unknown.")
            except (FormatError,) + ZIP_READ_ERRORS as e:
                result["warnings"].append("Package name not read from AndroidManifest.xml: %s" % e)
            if "assets/adi-registration.properties" in names:
                result["has_registration_snippet"] = True
    if not result["signers"]:
        result["no_signature"] = True
        result["warnings"].append("No signature found: the APK is unsigned (or its signatures are unreadable) and cannot be installed or registered.")
    _signer_warnings(result)
    return result


def inspect_aab(path):
    result = {"file": path, "kind": "aab", "warnings": [], "schemes": [], "signers": []}
    with _open_zip(path) as zf:
        for sig in v1_signatures(zf):
            result["schemes"] = ["jar"]
            if sig.get("error"):
                result["warnings"].append("%s: %s" % (sig["file"], sig["error"]))
            for der in sig["certificates"]:
                try:
                    rec = cert_record(der, "jar")
                except FormatError as e:
                    result["warnings"].append("jar signer certificate skipped: %s" % e)
                    continue
                rec["found_in"] = ["jar"]
                result["signers"].append(rec)
        try:
            attrs = proto_manifest(read_member(zf, "base/manifest/AndroidManifest.xml", MAX_MANIFEST))
            result["package"] = attrs.get("package")
            result["version_code"] = attrs.get("versionCode")
            result["version_name"] = attrs.get("versionName")
        except KeyError:
            result["warnings"].append("No base/manifest/AndroidManifest.xml in the bundle.")
        except (FormatError,) + ZIP_READ_ERRORS as e:
            result["warnings"].append("Package name not read from the bundle manifest: %s" % e)
    result["warnings"].append(
        "An app bundle is signed with the key you upload with. With Google Play App Signing (required for apps "
        "created on Play since August 2021), Play re-signs the APKs users install with the app signing key, so this "
        "is usually the UPLOAD key. Copy the app signing key's SHA-256 from Play Console (App integrity / App "
        "signing page) for Play installs; register this key only if you also sign APKs you ship elsewhere with it.")
    if not result["signers"]:
        result["no_signature"] = True
        result["warnings"].append("No signature found: the bundle is not signed.")
    _signer_warnings(result)
    return result


UPLOAD_SIGNATURE_NAME = re.compile(r"(?i)^upload[\w-]*\.(?:rsa|dsa|ec)$")
PEM_BLOCK = re.compile(r"-----BEGIN ((?:X509 )?CERTIFICATE|PKCS7|CMS)-----(.*?)-----END \1-----", re.S)


def _read_capped(path, cap):
    with open(path, "rb") as f:
        raw = f.read(cap + 1)
    if len(raw) > cap:
        raise FormatError("file is larger than %d bytes; not a certificate" % cap)
    return raw


def inspect_cert_file(path):
    """PEM (certificate or PKCS#7), DER certificate, or PKCS#7 SignedData such as META-INF/CERT.RSA."""
    raw = _read_capped(path, MAX_CERT_FILE)
    result = {"file": path, "kind": "certificate", "warnings": [], "schemes": [], "signers": []}
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")  # PEM bag attributes in another encoding; base64 is ASCII either way
    found = []  # (der, label)

    def from_pkcs7(blob, where):
        certs, signer_idx = pkcs7_certificates(blob)
        if not certs:
            raise FormatError("PKCS#7 %s holds no certificates" % where)
        for i in signer_idx:
            found.append((certs[i], "PKCS#7 signer"))
        extra = len(certs) - len(signer_idx)
        if extra:
            result["warnings"].append(
                "%d other certificate(s) in the PKCS#7 chain were skipped; only the signer's certificate is the "
                "app signing key." % extra)
        result["kind"] = "pkcs7"

    if "-----BEGIN " in text:
        has_key = "PRIVATE KEY-----" in text
        for m in PEM_BLOCK.finditer(text):
            try:
                blob = base64.b64decode("".join(m.group(2).split()), validate=True)
            except (binascii.Error, ValueError) as e:
                result["warnings"].append("A PEM %s block is not valid base64 (%s) and was skipped." % (m.group(1), e))
                continue
            if m.group(1) in ("PKCS7", "CMS"):
                from_pkcs7(blob, "PEM block")
            else:
                found.append((blob, "certificate"))
        if has_key:
            if not found:
                raise FormatError("this file holds a PRIVATE KEY and no certificate. Do not share it or commit it. "
                                  "Export only the certificate (keytool -exportcert -rfc ...) and run this tool on that.")
            result["warnings"].insert(0,
                "WARNING: this file also contains a PRIVATE KEY. The key was not read or printed; the fingerprint "
                "is from the certificate only. Do not share, upload, paste or commit this file. Export just the "
                "certificate (keytool -exportcert -rfc) for anything you hand to others.")
        if not found:
            raise FormatError("no usable CERTIFICATE or PKCS7 block in this PEM file%s"
                              % ("".join(" " + w for w in result["warnings"])))
    elif is_pkcs7(raw) or path.lower().endswith(PKCS7_EXTS):
        from_pkcs7(raw, "file")
        if UPLOAD_SIGNATURE_NAME.match(os.path.basename(path)):
            result["likely_upload_key"] = True
            result["warnings"].append(
                "This signature file is named %s. Jar signature files are named after the key alias, and an "
                "`upload` alias is the usual Play upload key (for example META-INF/UPLOAD.RSA inside an app "
                "bundle). Devices that install from Google Play see Play's app signing key instead; copy its SHA-256 "
                "from Play Console. Register this key only if it also signs APKs you ship outside Play."
                % os.path.basename(path))
    else:
        found.append((raw, "certificate"))
    for der, label in found:
        try:
            rec = cert_record(der, label)
        except FormatError as e:
            if len(found) == 1:
                raise FormatError("not a PEM, DER X.509 or PKCS#7 certificate file: %s" % e)
            result["warnings"].append("A certificate was skipped: %s" % e)
            continue
        rec["found_in"] = [label]
        result["signers"].append(rec)
    if not result["signers"]:
        raise FormatError("no parseable certificate found; no fingerprint given")
    _signer_warnings(result)
    return result


def keystore_advice(path, alias=None):
    with open(path, "rb") as f:
        magic = f.read(4)
    kind = {b"\xfe\xed\xfe\xed": "JKS", b"\xce\xce\xce\xce": "JCEKS"}.get(magic)
    if kind is None:
        kind = "PKCS12" if magic[:1] == b"\x30" else "keystore"
    cmd = ["keytool", "-list", "-v", "-keystore", path]
    if alias:
        cmd += ["-alias", alias]
    return {
        "file": path,
        "kind": "keystore",
        "keystore_type": kind,
        "signers": [],
        "schemes": [],
        "command": " ".join(shlex.quote(c) for c in cmd),
        "warnings": [
            "Keystores are not parsed: reading one needs its password, and this tool never handles passwords "
            "or private keys. Run the command yourself; keytool asks for the password interactively. Look for "
            "the 'SHA256:' line under 'Certificate fingerprints'.",
            "Never commit a keystore or its passwords, and never paste them into a chat.",
        ],
    }


def _signer_warnings(result):
    for s in result["signers"]:
        if s.get("is_debug_certificate"):
            result["warnings"].append(
                "Signed with the Android debug certificate (%s). Debug-signed builds are for ADB installs on your "
                "own devices; do not register this key or ship this file." % s["sha256"])
    distinct = {s["sha256"] for s in result["signers"]}
    if len(distinct) > 1:
        result["warnings"].append(
            "More than one signing certificate found (%d). Register every certificate that signs APKs your users "
            "install; the consoles accept several keys per package name." % len(distinct))


def inspect(path, alias=None):
    low = path.lower()
    if low.endswith(KEYSTORE_EXTS):
        return keystore_advice(path, alias)
    if low.endswith(CERT_EXTS):
        return inspect_cert_file(path)
    if low.endswith(".aab"):
        return inspect_aab(path)
    with open(path, "rb") as f:
        head = f.read(4)
    if head == b"PK\x03\x04" or low.endswith((".apk", ".apks", ".zip", ".jar")):
        if not low.endswith(".apk"):
            with _open_zip(path) as zf:
                if "BundleConfig.pb" in zf.namelist():
                    return inspect_aab(path)
        return inspect_apk(path)
    if head in (b"\xfe\xed\xfe\xed", b"\xce\xce\xce\xce"):
        return keystore_advice(path, alias)
    return inspect_cert_file(path)


# ---------------------------------------------------------------- Output

def render_markdown(results):
    lines = ["# Signing certificate fingerprints", ""]
    for r in results:
        lines.append("## `%s` (%s)" % (r["file"], r["kind"]))
        lines.append("")
        if r.get("no_signature"):
            lines += ["**No signature found.** No fingerprint was produced for this file; sign it (or use the "
                      "signed build) and run this tool again.", ""]
        if r.get("error"):
            lines += ["**Error:** %s" % r["error"], "", "No fingerprint was produced for this file."]
            if r.get("warnings"):
                lines += ["", "**Notes**", ""] + ["- %s" % w for w in r["warnings"]]
            lines.append("")
            continue
        if r["kind"] == "keystore":
            lines += ["Keystore type: %s. Run:" % r["keystore_type"], "", "```bash", r["command"], "```", ""]
        if r.get("package"):
            ver = ""
            if r.get("version_name") or r.get("version_code"):
                ver = " (version %s, code %s)" % (r.get("version_name"), r.get("version_code"))
            lines += ["- **Package name:** `%s`%s" % (r["package"], ver)]
        if r.get("schemes"):
            lines.append("- **Signature schemes found:** %s" % ", ".join(r["schemes"]))
        for i, s in enumerate(r["signers"], 1):
            lines += [
                "",
                "### Signer %d%s" % (i, " (DEBUG certificate)" if s.get("is_debug_certificate") else ""),
                "",
                "| | |",
                "|---|---|",
                "| SHA-256%s | `%s` |" % (" (debug key: never register)" if s.get("is_debug_certificate")
                                          else " (what the consoles ask for)", s["sha256"]),
                "| SHA-256, lowercase hex (Developer ID Status API) | `%s` |" % s["sha256_hex"],
                "| SHA-1 | `%s` |" % s["sha1"],
            ]
            for key, label in (("subject", "Subject"), ("issuer", "Issuer"), ("valid_from", "Valid from"),
                               ("valid_until", "Valid until"), ("key_algorithm", "Key")):
                if s.get(key):
                    val = s[key]
                    if key == "key_algorithm" and s.get("key_bits"):
                        val = "%s %d-bit" % (val, s["key_bits"])
                    lines.append("| %s | %s |" % (label, val))
            lines.append("| Found in | %s |" % ", ".join(s.get("found_in", [])))
            if s.get("sdk_ranges"):
                lines.append("| Used for | %s |" % "; ".join(s["sdk_ranges"]))
        if r.get("lineage"):
            lines += ["", "Key rotation lineage (oldest first): " + " -> ".join("`%s`" % x for x in r["lineage"])]
        if r.get("warnings"):
            lines += ["", "**Notes**", ""] + ["- %s" % w for w in r["warnings"]]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def main(argv=None):
    p = argparse.ArgumentParser(
        description="Print SHA-256/SHA-1 signing-certificate fingerprints and the package name from APK, AAB, "
                    "PEM/DER certificate files (Android developer verification package name registration). "
                    "For keystores it prints the keytool command instead; it never reads passwords.")
    p.add_argument("files", nargs="+", help="APK, AAB, certificate (.pem/.crt/.der) or keystore files")
    p.add_argument("--json", action="store_true", help="Output JSON instead of markdown")
    p.add_argument("--format", choices=("markdown", "json"), help="Same as --json when set to json")
    p.add_argument("--alias", help="Key alias to put in the keytool command for keystores")
    args = p.parse_args(argv)
    results = []
    for path in args.files:
        try:
            if not os.path.isfile(path):
                raise FormatError("file not found")
            results.append(inspect(path, args.alias))
        except Exception as e:  # one bad file must not stop the others
            msg = str(e) if isinstance(e, (FormatError, OSError, zipfile.BadZipFile)) else "%s: %s" % (
                type(e).__name__, e)
            results.append({"file": path, "kind": "unknown", "error": msg, "signers": [], "warnings": []})
    if args.json or args.format == "json":
        out = {"generated": datetime.date.today().isoformat(), "results": results}
        print(json.dumps(out, indent=2, default=str))
    else:
        sys.stdout.write(render_markdown(results))
    # Exit 1 when no file gave a fingerprint: errors and unsigned APKs/bundles alike (keystores only get advice).
    return 1 if all(r.get("error") or r.get("no_signature") for r in results) else 0


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
