"""Tests for cert_fingerprint.py. Offline; fixtures were generated once with openssl.

Expected fingerprints were recorded from:
  openssl x509 -in <cert>.pem -noout -fingerprint -sha256   (and -sha1)
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures")
sys.path.insert(0, os.path.join(HERE, "..", "skills", "android-developer-verification", "scripts"))
sys.path.insert(0, HERE)

import apk_builder  # noqa: E402
import cert_fingerprint as cf  # noqa: E402

# openssl x509 -fingerprint output for the committed fixtures
RSA_SHA256 = "90:02:EE:8A:9C:4D:BD:BE:08:FE:4D:D4:D8:10:31:15:0A:0D:E4:4F:41:97:EC:17:8B:90:8B:06:B7:DE:15:C7"
RSA_SHA1 = "F7:0E:DC:9B:D3:BE:91:D2:B7:A4:F8:12:4D:10:35:89:0F:B3:0B:4C"
EC_SHA256 = "9F:07:89:4C:81:15:81:3D:FF:11:AF:BE:43:82:3A:82:61:4B:AE:5B:65:B3:F6:DF:63:A5:61:2E:17:38:C0:FF"
EC_SHA1 = "2D:53:67:AE:28:AB:6B:09:48:36:74:06:4E:31:3E:0C:D7:AC:F4:AF"
DEBUG_SHA256 = "10:A9:CE:C7:37:07:E0:E0:F6:C1:BF:B8:9E:7D:14:04:A5:95:F4:2E:00:1B:E3:EF:16:F5:DD:89:8D:74:64:CE"


def fixture(name):
    with open(os.path.join(FIX, name), "rb") as f:
        return f.read()


RSA_DER = fixture("release_rsa.der")
EC_DER = fixture("rotated_ec.der")
DEBUG_DER = fixture("android_debug.der")
PKCS7 = fixture("CERT.RSA")  # openssl cms -sign by the RSA key, with the EC cert added as an extra chain cert


def run(args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cf.main(args)
    return code, out.getvalue()


class TempFiles(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, data):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as f:
            f.write(data)
        return path


class CertificateFiles(TempFiles):
    def test_der_matches_openssl(self):
        r = cf.inspect(os.path.join(FIX, "release_rsa.der"))
        s = r["signers"][0]
        self.assertEqual(s["sha256"], RSA_SHA256)
        self.assertEqual(s["sha1"], RSA_SHA1)
        self.assertEqual(s["sha256_hex"], RSA_SHA256.replace(":", "").lower())
        self.assertEqual(s["subject"], "CN=Example Release Key,O=Example Test,C=US")
        self.assertEqual(s["key_algorithm"], "RSA")
        self.assertEqual(s["key_bits"], 2048)
        self.assertEqual(s["valid_until"], "2051-12-11")
        self.assertFalse(s["is_debug_certificate"])

    def test_pem_matches_der(self):
        r = cf.inspect(os.path.join(FIX, "release_rsa.pem"))
        self.assertEqual(r["signers"][0]["sha256"], RSA_SHA256)

    def test_ec_certificate(self):
        r = cf.inspect(os.path.join(FIX, "rotated_ec.der"))
        self.assertEqual(r["signers"][0]["sha256"], EC_SHA256)
        self.assertEqual(r["signers"][0]["sha1"], EC_SHA1)
        self.assertEqual(r["signers"][0]["key_algorithm"], "EC")
        self.assertEqual(r["signers"][0]["key_bits"], 256)

    def test_debug_certificate_is_flagged(self):
        r = cf.inspect(os.path.join(FIX, "android_debug.der"))
        self.assertTrue(r["signers"][0]["is_debug_certificate"])
        self.assertEqual(r["signers"][0]["sha256"], DEBUG_SHA256)
        self.assertTrue(any("debug" in w.lower() for w in r["warnings"]))

    def test_private_key_pem_is_refused_without_echoing_it(self):
        secret = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQ"
        path = self.write("key.pem", ("-----BEGIN PRIVATE KEY-----\n%s\n-----END PRIVATE KEY-----\n" % secret).encode())
        code, out = run([path])
        self.assertEqual(code, 1)
        self.assertIn("PRIVATE KEY", out)
        self.assertNotIn(secret, out)


class Pkcs7(unittest.TestCase):
    def test_signer_certificate_is_identified_in_chain(self):
        certs, signers = cf.pkcs7_certificates(PKCS7)
        self.assertEqual(len(certs), 2)
        self.assertEqual(len(signers), 1)
        self.assertEqual(certs[signers[0]], RSA_DER)


class ApkSigningBlock(TempFiles):
    def test_v1_only(self):
        apk = apk_builder.build_apk("com.example.v1", v1_rsa=PKCS7)
        r = cf.inspect(self.write("a.apk", apk))
        self.assertEqual(r["package"], "com.example.v1")
        self.assertEqual(r["schemes"], ["v1"])
        self.assertEqual([s["sha256"] for s in r["signers"]], [RSA_SHA256])  # the extra chain cert is not a signer

    def test_v2_block_and_v1_same_key(self):
        apk = apk_builder.build_apk("com.example.app", v1_rsa=PKCS7, v2_certs=[RSA_DER])
        r = cf.inspect(self.write("a.apk", apk))
        self.assertEqual(r["schemes"], ["v1", "v2"])
        self.assertEqual(len(r["signers"]), 1)
        self.assertEqual(sorted(r["signers"][0]["found_in"]), ["v1", "v2"])
        self.assertFalse(any("More than one" in w for w in r["warnings"]))

    def test_v2_block_parsing_directly(self):
        signers = cf.parse_v2v3_block(apk_builder.v2_value([EC_DER, RSA_DER]), "v2")
        self.assertEqual(signers[0]["certificates"], [EC_DER, RSA_DER])

    def test_v3_rotation_with_lineage_and_v31(self):
        apk = apk_builder.build_apk("com.example.rotated", v2_certs=[RSA_DER], v3_certs=[RSA_DER],
                                    v31_certs=[EC_DER], lineage=[RSA_DER, EC_DER])
        r = cf.inspect(self.write("r.apk", apk))
        self.assertEqual(r["schemes"], ["v2", "v3", "v3.1"])
        self.assertEqual({s["sha256"] for s in r["signers"]}, {RSA_SHA256, EC_SHA256})
        self.assertEqual(r["lineage"], [RSA_SHA256, EC_SHA256])
        self.assertTrue(any("More than one signing certificate" in w for w in r["warnings"]))
        ec = [s for s in r["signers"] if s["sha256"] == EC_SHA256][0]
        self.assertIn("v3.1: API 33-max", ec["sdk_ranges"])

    def test_source_stamp_hint(self):
        apk = apk_builder.build_apk("com.example.play", v2_certs=[RSA_DER], stamp=True)
        r = cf.inspect(self.write("p.apk", apk))
        self.assertTrue(r.get("source_stamp"))

    def test_debug_signed_apk_warns(self):
        apk = apk_builder.build_apk("com.example.app.debug", v2_certs=[DEBUG_DER])
        r = cf.inspect(self.write("d.apk", apk))
        self.assertTrue(r["signers"][0]["is_debug_certificate"])

    def test_unsigned_apk(self):
        r = cf.inspect(self.write("u.apk", apk_builder.build_apk("com.example.unsigned")))
        self.assertEqual(r["signers"], [])
        self.assertTrue(any("unsigned" in w for w in r["warnings"]))

    def test_corrupt_block_is_reported_not_crashing(self):
        apk = bytearray(apk_builder.build_apk("com.example.app", v2_certs=[RSA_DER]))
        i = apk.find(b"APK Sig Block 42")
        apk[i - 8:i] = (10 ** 9).to_bytes(8, "little")  # footer size points outside the file
        r = cf.inspect(self.write("c.apk", bytes(apk)))
        self.assertTrue(any("Signing Block" in w for w in r["warnings"]))

    def test_registration_snippet_detected(self):
        apk = apk_builder.build_apk("com.example.app", v2_certs=[RSA_DER],
                                    extra_entries={"assets/adi-registration.properties": b"token"})
        r = cf.inspect(self.write("s.apk", apk))
        self.assertTrue(r.get("has_registration_snippet"))


class Axml(unittest.TestCase):
    def test_utf16_manifest(self):
        attrs = cf.axml_manifest(apk_builder.build_axml("org.example.notes", 42, "4.2"))
        self.assertEqual(attrs["package"], "org.example.notes")
        self.assertEqual(attrs["versionCode"], 42)
        self.assertEqual(attrs["versionName"], "4.2")

    def test_utf8_manifest(self):
        attrs = cf.axml_manifest(apk_builder.build_axml("org.example.utf8", utf8=True))
        self.assertEqual(attrs["package"], "org.example.utf8")

    def test_attribute_names_from_resource_map(self):
        attrs = cf.axml_manifest(apk_builder.build_axml("org.example.min", 7, "7.0", strip_attr_names=True))
        self.assertEqual(attrs["versionCode"], 7)
        self.assertEqual(attrs["package"], "org.example.min")

    def test_not_axml(self):
        with self.assertRaises(cf.FormatError):
            cf.axml_manifest(b"<manifest package='x'/>")


class Bundles(TempFiles):
    def test_aab_reads_package_and_warns_about_upload_key(self):
        path = self.write("app.aab", apk_builder.build_aab("com.example.bundle", PKCS7))
        r = cf.inspect(path)
        self.assertEqual(r["kind"], "aab")
        self.assertEqual(r["package"], "com.example.bundle")
        self.assertEqual(r["signers"][0]["sha256"], RSA_SHA256)
        self.assertTrue(any("UPLOAD key" in w for w in r["warnings"]))


class Keystores(TempFiles):
    def test_keystore_prints_keytool_command_only(self):
        path = self.write("release.jks", b"\xfe\xed\xfe\xed" + b"\x00" * 60)
        r = cf.inspect(path, alias="upload")
        self.assertEqual(r["kind"], "keystore")
        self.assertEqual(r["keystore_type"], "JKS")
        self.assertIn("keytool -list -v -keystore", r["command"])
        self.assertIn("-alias upload", r["command"])
        self.assertNotIn("storepass", r["command"])

    def test_p12_extension(self):
        r = cf.inspect(self.write("k.p12", b"\x30\x82\x01\x00"))
        self.assertEqual(r["keystore_type"], "PKCS12")


class Cli(TempFiles):
    def test_json_and_markdown(self):
        path = self.write("a.apk", apk_builder.build_apk("com.example.cli", v2_certs=[RSA_DER]))
        code, out = run([path, "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["results"][0]["package"], "com.example.cli")
        code, md = run([path])
        self.assertIn(RSA_SHA256, md)
        self.assertIn("com.example.cli", md)

    def test_missing_file(self):
        code, out = run([os.path.join(self.tmp.name, "nope.apk")])
        self.assertEqual(code, 1)
        self.assertIn("not found", out)

    def test_help(self):
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(io.StringIO()):
            cf.main(["--help"])
        self.assertEqual(cm.exception.code, 0)


# Real, public signing certificate of Thunderbird for Android 17.0 (net.thunderbird.android), extracted from the
# release APK's META-INF/TB-RELEA.RSA. Expected value recorded with `keytool -printcert -jarfile` on that APK.
TB_SHA256 = "B6:52:47:79:B3:DB:BC:5A:C1:7A:5A:C2:71:DD:B2:9D:CF:BF:72:35:78:C2:38:E0:3C:3C:21:78:11:35:6D:D1"
TB_SHA1 = "4B:D9:EA:78:5D:BB:B1:32:5C:11:F6:88:9E:90:BE:0C:7C:C7:B8:26"


def pem(der, label="CERTIFICATE"):
    import base64
    b = base64.b64encode(der).decode()
    return "-----BEGIN %s-----\n%s\n-----END %s-----\n" % (label, "\n".join(b[i:i + 64] for i in range(0, len(b), 64)), label)


class RealApkCertificate(TempFiles):
    def test_thunderbird_cert_der_matches_keytool(self):
        r = cf.inspect(os.path.join(FIX, "thunderbird_17.0_cert.der"))
        self.assertEqual(r["signers"][0]["sha256"], TB_SHA256)
        self.assertEqual(r["signers"][0]["sha1"], TB_SHA1)
        self.assertIn("CN=Android Team", r["signers"][0]["subject"])

    def test_thunderbird_v1_signature_file_matches_keytool(self):
        r = cf.inspect(os.path.join(FIX, "thunderbird_17.0_TB-RELEA.RSA"))
        self.assertEqual([s["sha256"] for s in r["signers"]], [TB_SHA256])

    def test_thunderbird_cert_inside_apk_v1_v2(self):
        der = fixture("thunderbird_17.0_cert.der")
        r = cf.inspect(self.write("tb.apk", apk_builder.build_apk(
            "net.thunderbird.android", v1_rsa=fixture("thunderbird_17.0_TB-RELEA.RSA"), v2_certs=[der])))
        self.assertEqual([s["sha256"] for s in r["signers"]], [TB_SHA256])
        self.assertEqual(r["package"], "net.thunderbird.android")


class ReviewRegressions(TempFiles):
    """Regression tests for the independent review (finding numbers in test names)."""

    def test_02_pkcs7_der_with_other_extension_is_not_hashed_whole(self):
        import hashlib
        for name in ("CERT.der", "cert.bin", "CERT.RSA", "x.p7b"):
            r = cf.inspect(self.write(name, PKCS7))
            self.assertEqual([s["sha256"] for s in r["signers"]], [RSA_SHA256], name)
            whole = cf.fmt_colon(hashlib.sha256(PKCS7).digest())
            self.assertNotIn(whole, json.dumps(r))

    def test_02_pkcs7_pem_block(self):
        r = cf.inspect(self.write("c.pem", pem(PKCS7, "PKCS7").encode()))
        self.assertEqual([s["sha256"] for s in r["signers"]], [RSA_SHA256])

    def test_02_unparseable_der_gives_error_and_no_fingerprint(self):
        import hashlib
        junk = b"\x30\x03\x02\x01\x01"
        code, out = run([self.write("junk.der", junk)])
        self.assertEqual(code, 1)
        self.assertIn("No fingerprint", out)
        self.assertNotIn(cf.fmt_colon(hashlib.sha256(junk).digest()), out)
        with self.assertRaises(cf.FormatError):
            cf.cert_record(junk, "x")

    def test_02_trailing_bytes_are_not_fingerprinted(self):
        with self.assertRaises(cf.FormatError):
            cf.cert_record(RSA_DER + b"\x00", "x")

    def test_02_markdown_shows_warnings_for_errors(self):
        out = cf.render_markdown([{"file": "f", "kind": "unknown", "error": "boom", "signers": [],
                                   "warnings": ["note-xyz"]}])
        self.assertIn("note-xyz", out)

    def test_06_nested_indefinite_length_is_bounded(self):
        with self.assertRaises(cf.FormatError):
            cf.der_header(b"\x30\x80" * 5000, 0)
        r = cf.inspect(self.write("r.apk", apk_builder.build_apk("com.x", v1_rsa=b"\x30\x80" * 5000)))
        self.assertEqual(r["signers"], [])
        self.assertTrue(any("deeper" in w for w in r["warnings"]))
        r = cf.inspect(self.write("d.apk", apk_builder.build_apk("com.x", v2_certs=[b"\x30\x80" * 5000])))
        self.assertEqual(r["signers"], [])

    def test_06_one_bad_file_does_not_stop_the_run(self):
        good = os.path.join(FIX, "release_rsa.der")
        bad = self.write("bad.aab", b"not a zip!!")
        code, out = run(["--json", bad, good])
        self.assertEqual(code, 0)
        res = json.loads(out)["results"]
        self.assertIn("error", res[0])
        self.assertEqual(res[1]["signers"][0]["sha256"], RSA_SHA256)

    def test_06_unexpected_exception_is_caught_per_file(self):
        good = os.path.join(FIX, "release_rsa.der")
        orig = cf.inspect

        def boom(path, alias=None):
            if path.endswith(".apk"):
                raise RecursionError("simulated")
            return orig(path, alias)
        cf.inspect = boom
        try:
            code, out = run(["--json", self.write("x.apk", b"PK"), good])
        finally:
            cf.inspect = orig
        res = json.loads(out)["results"]
        self.assertIn("RecursionError", res[0]["error"])
        self.assertEqual(code, 0)

    def test_07_zip_bomb_manifest_is_not_read(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("AndroidManifest.xml", apk_builder.build_axml("com.x") + b"\0" * (cf.MAX_MANIFEST + 10))
            z.writestr("META-INF/CERT.RSA", PKCS7)
        r = cf.inspect(self.write("bomb.apk", buf.getvalue()))
        self.assertIsNone(r.get("package"))
        self.assertTrue(any("limit" in w for w in r["warnings"]))
        self.assertEqual(r["signers"][0]["sha256"], RSA_SHA256)

    def test_07_oversized_signature_file_is_not_read(self):
        apk = apk_builder.build_zip({"AndroidManifest.xml": apk_builder.build_axml("com.x"),
                                     "META-INF/CERT.RSA": b"\0" * (cf.MAX_SIGNATURE_FILE + 1)})
        r = cf.inspect(self.write("big.apk", apk))
        self.assertTrue(any("limit" in w for w in r["warnings"]))

    def test_07_signing_block_read_by_seek(self):
        apk = apk_builder.build_apk("com.x", v2_certs=[RSA_DER])
        path = self.write("s.apk", apk)
        with open(path, "rb") as f:
            self.assertIn(0x7109871A, cf.find_signing_block(f))
        self.assertIn(0x7109871A, cf.find_signing_block(apk))

    def test_07_huge_string_pool_count(self):
        import struct
        ax = bytearray(apk_builder.build_axml("com.x"))
        struct.pack_into("<I", ax, 16, 0x3FFFFFFF)
        with self.assertRaises(cf.FormatError):
            cf.axml_manifest(bytes(ax))

    def test_07_apk_set_gets_clear_message(self):
        inner = apk_builder.build_apk("com.x", v2_certs=[RSA_DER])
        code, out = run([self.write("set.apks", apk_builder.build_zip({"toc.pb": b"", "splits/base-master.apk": inner}))])
        self.assertEqual(code, 1)
        self.assertIn("base-master.apk", out)

    def test_13_pem_with_bom_and_latin1_bag_attributes(self):
        body = pem(RSA_DER)
        r = cf.inspect(self.write("bom.pem", b"\xef\xbb\xbf" + body.encode()))
        self.assertEqual(r["signers"][0]["sha256"], RSA_SHA256)
        bag = "Bag Attributes\n    friendlyName: cl\u00e9\n" + body
        for enc in ("utf-8", "latin-1"):
            r = cf.inspect(self.write("bag-%s.pem" % enc, bag.encode(enc)))
            self.assertEqual(r["signers"][0]["sha256"], RSA_SHA256, enc)

    def test_13_bad_base64_is_an_error_not_a_crash(self):
        code, out = run([self.write("b.pem", b"-----BEGIN CERTIFICATE-----\n@@@not base64@@@\n-----END CERTIFICATE-----\n")])
        self.assertEqual(code, 1)
        self.assertIn("base64", out)

    def test_13_cert_plus_private_key_warns_and_never_prints_key(self):
        secret = "MIIEvQIBADANBgkqhkiG9w0BAQEFAASCBKcwggSjAgEAAoIBAQ"
        text = pem(RSA_DER) + "-----BEGIN PRIVATE KEY-----\n%s\n-----END PRIVATE KEY-----\n" % secret
        code, out = run([self.write("combo.pem", text.encode())])
        self.assertEqual(code, 0)
        self.assertIn(RSA_SHA256, out)
        self.assertIn("PRIVATE KEY", out)
        self.assertIn("commit", out)
        self.assertNotIn(secret, out)


class AcceptanceRegressions(TempFiles):
    """Regression tests for the acceptance-testing bug list (bug numbers in test names)."""

    def test_bug12_unsigned_apk_exits_nonzero_like_a_non_zip(self):
        unsigned = self.write("u.apk", apk_builder.build_apk("com.example.unsigned"))
        code, out = run([unsigned])
        self.assertEqual(code, 1)
        self.assertIn("No signature found", out)
        code, _ = run([self.write("notzip.apk", b"not a zip at all")])
        self.assertEqual(code, 1)
        code, out = run([unsigned, "--json"])
        self.assertEqual(code, 1)
        self.assertTrue(json.loads(out)["results"][0]["no_signature"])
        code, _ = run([unsigned, os.path.join(FIX, "release_rsa.der")])  # one good file: success, as before
        self.assertEqual(code, 0)

    def test_bug12_upload_rsa_is_flagged_as_likely_upload_key(self):
        r = cf.inspect(self.write("UPLOAD.RSA", PKCS7))
        self.assertTrue(r.get("likely_upload_key"))
        self.assertTrue(any("upload" in w and "app signing key" in w for w in r["warnings"]))
        self.assertEqual(r["signers"][0]["sha256"], RSA_SHA256)
        r = cf.inspect(self.write("CERT.RSA", PKCS7))
        self.assertFalse(r.get("likely_upload_key"))


if __name__ == "__main__":
    unittest.main()
