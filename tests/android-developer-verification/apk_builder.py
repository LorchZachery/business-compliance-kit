"""Builds tiny synthetic APKs, AABs and binary manifests for the tests. No Android SDK needed.

The signatures inside are structurally valid (the parser reads them) but not cryptographically
valid: the tests check that fingerprints are read from the right place, not that Android would
accept the APK.
"""
import io
import struct
import zipfile

V2_ID = 0x7109871A
V3_ID = 0xF05368C0
V31_ID = 0x1B93AD61
STAMP_ID = 0x6DFF800D
PADDING_ID = 0x42726577
LINEAGE_ATTR = 0x3BA06F8C


def lp(b):
    return struct.pack("<I", len(b)) + b


def _digests():
    return lp(lp(struct.pack("<I", 0x0103) + lp(b"\x00" * 32)))


def v2_value(certs):
    signed = lp(_digests()) + lp(b"".join(lp(c) for c in certs)) + lp(b"")
    signer = lp(signed) + lp(lp(struct.pack("<I", 0x0103) + lp(b"sig"))) + lp(b"pubkey")
    return lp(lp(signer))


def lineage_value(certs):
    nodes = b""
    for c in certs:
        signed = lp(c) + struct.pack("<I", 0x0103)
        nodes += lp(lp(signed) + struct.pack("<II", 0, 0x0103) + lp(b"sig"))
    return struct.pack("<I", 1) + nodes


def v3_value(certs, min_sdk=24, max_sdk=0x7FFFFFFF, lineage=None):
    attrs = b""
    if lineage:
        attrs = lp(struct.pack("<I", LINEAGE_ATTR) + lineage_value(lineage))
    signed = (lp(_digests()) + lp(b"".join(lp(c) for c in certs)) + struct.pack("<II", min_sdk, max_sdk)
              + lp(attrs))
    signer = (lp(signed) + struct.pack("<II", min_sdk, max_sdk)
              + lp(lp(struct.pack("<I", 0x0103) + lp(b"sig"))) + lp(b"pubkey"))
    return lp(lp(signer))


def build_zip(entries):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


def insert_signing_block(zip_bytes, pairs):
    """Insert an APK Signing Block with the given {id: value} pairs before the central directory."""
    eocd = zip_bytes.rfind(b"PK\x05\x06")
    cd_offset = struct.unpack_from("<I", zip_bytes, eocd + 16)[0]
    body = b"".join(struct.pack("<QI", len(v) + 4, k) + v for k, v in pairs.items())
    size = len(body) + 8 + 16
    block = struct.pack("<Q", size) + body + struct.pack("<Q", size) + b"APK Sig Block 42"
    out = bytearray(zip_bytes[:cd_offset] + block + zip_bytes[cd_offset:])
    new_eocd = eocd + len(block)
    struct.pack_into("<I", out, new_eocd + 16, cd_offset + len(block))
    return bytes(out)


def _string_pool(strings, utf8=False):
    data = b""
    offsets = []
    for s in strings:
        offsets.append(len(data))
        if utf8:
            enc = s.encode("utf-8")
            data += bytes([len(s), len(enc)]) + enc + b"\x00"
        else:
            data += struct.pack("<H", len(s)) + s.encode("utf-16-le") + b"\x00\x00"
    while len(data) % 4:
        data += b"\x00"
    header_size = 28
    strings_start = header_size + 4 * len(strings)
    size = strings_start + len(data)
    head = struct.pack("<HHIIIIII", 0x0001, header_size, size, len(strings), 0,
                       0x100 if utf8 else 0, strings_start, 0)
    return head + struct.pack("<%dI" % len(strings), *offsets) + data


def build_axml(package, version_code=1, version_name="1.0", utf8=False, strip_attr_names=False):
    """A minimal binary AndroidManifest.xml: <manifest package versionCode versionName/>."""
    strings = ["" if strip_attr_names else "versionCode", "" if strip_attr_names else "versionName",
               "android", "http://schemas.android.com/apk/res/android", "package", "manifest",
               package, version_name]
    pool = _string_pool(strings, utf8)
    resmap = struct.pack("<HHI", 0x0180, 8, 16) + struct.pack("<II", 0x0101021B, 0x0101021C)
    ns = struct.pack("<HHIII", 0x0100, 16, 24, 1, 0xFFFFFFFF) + struct.pack("<II", 2, 3)
    attrs = (struct.pack("<IIIHBBI", 3, 0, 0xFFFFFFFF, 8, 0, 0x10, version_code)
             + struct.pack("<IIIHBBI", 3, 1, 7, 8, 0, 0x03, 7)
             + struct.pack("<IIIHBBI", 0xFFFFFFFF, 4, 6, 8, 0, 0x03, 6))
    ext = struct.pack("<IIHHHHHH", 0xFFFFFFFF, 5, 20, 20, 3, 0, 0, 0)
    elem_body = struct.pack("<II", 1, 0xFFFFFFFF) + ext + attrs
    elem = struct.pack("<HHI", 0x0102, 16, 8 + len(elem_body)) + elem_body
    body = pool + resmap + ns + elem
    return struct.pack("<HHI", 0x0003, 8, 8 + len(body)) + body


def _pb_key(field, wt):
    return bytes([(field << 3) | wt])


def _pb_str(field, b):
    if isinstance(b, str):
        b = b.encode("utf-8")
    assert len(b) < 128
    return _pb_key(field, 2) + bytes([len(b)]) + b


def build_proto_manifest(package):
    attr = _pb_str(1, "") + _pb_str(2, "package") + _pb_str(3, package)
    elem = _pb_str(3, "manifest") + _pb_str(4, attr)
    return _pb_str(1, elem)


def build_apk(package, v1_rsa=None, v2_certs=None, v3_certs=None, v31_certs=None, lineage=None,
              stamp=False, extra_entries=None):
    entries = {"AndroidManifest.xml": build_axml(package), "classes.dex": b"dex\n035\x00"}
    if v1_rsa is not None:
        entries["META-INF/MANIFEST.MF"] = b"Manifest-Version: 1.0\r\n\r\n"
        entries["META-INF/CERT.SF"] = b"Signature-Version: 1.0\r\n\r\n"
        entries["META-INF/CERT.RSA"] = v1_rsa
    entries.update(extra_entries or {})
    z = build_zip(entries)
    pairs = {}
    if v2_certs:
        pairs[V2_ID] = v2_value(v2_certs)
    if v3_certs:
        pairs[V3_ID] = v3_value(v3_certs, lineage=lineage)
    if v31_certs:
        pairs[V31_ID] = v3_value(v31_certs, min_sdk=33)
    if stamp:
        pairs[STAMP_ID] = lp(b"stamp")
    if pairs:
        pairs[PADDING_ID] = b"\x00" * 8
        z = insert_signing_block(z, pairs)
    return z


def build_aab(package, rsa_pkcs7):
    return build_zip({
        "BundleConfig.pb": b"",
        "base/manifest/AndroidManifest.xml": build_proto_manifest(package),
        "base/dex/classes.dex": b"dex\n035\x00",
        "META-INF/MANIFEST.MF": b"Manifest-Version: 1.0\r\n\r\n",
        "META-INF/UPLOAD.SF": b"Signature-Version: 1.0\r\n\r\n",
        "META-INF/UPLOAD.RSA": rsa_pkcs7,
    })
