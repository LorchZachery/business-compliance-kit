"""Tests for scan_project.py: Gradle syntax variants, cross-platform configs, signing and secrets."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "android-developer-verification", "scripts"))

import scan_project as sp  # noqa: E402

SECRET = "Hunter2-SuperSecret!"


class Repo(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def write(self, path, text):
        full = os.path.join(self.dir, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(textwrap.dedent(text))
        return full

    def scan(self):
        return sp.scan(self.dir)

    def pkgs(self, result, ships=None):
        return sorted(p["package"] or p["pattern"] for p in result["packages"]
                      if ships is None or p["ships"] == ships)

    def variant(self, result, name, module=0):
        for v in result["modules"][module]["variants"]:
            if v["variant"] == name:
                return v
        raise AssertionError("no variant %s in %s" % (name, [v["variant"] for v in result["modules"][module]["variants"]]))


class GroovyBasics(Repo):
    def test_application_id_and_debug_suffix(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                namespace 'com.acme.app'
                defaultConfig {
                    applicationId "com.acme.app"   // the real one
                    // applicationId "com.wrong.commented"
                    /* applicationId "com.wrong.block" */
                }
                buildTypes {
                    debug { applicationIdSuffix ".debug" }
                    release { minifyEnabled true }
                }
            }
        """)
        r = self.scan()
        self.assertEqual(self.pkgs(r, ships=True), ["com.acme.app"])
        self.assertEqual(self.pkgs(r, ships=False), ["com.acme.app.debug"])
        self.assertNotIn("com.wrong", json.dumps(r))

    def test_suffix_without_dot_gets_one(self):
        self.write("app/build.gradle", """
            apply plugin: 'com.android.application'
            android {
                defaultConfig { applicationId 'org.x' }
                buildTypes { beta { applicationIdSuffix 'beta' } }
            }
        """)
        self.assertIn("org.x.beta", self.pkgs(self.scan(), ships=True))

    def test_flavors_without_explicit_dimension(self):
        self.write("app/build.gradle", """
            plugins { id("com.android.application") }
            android {
                defaultConfig { applicationId "org.example.notes" }
                productFlavors {
                    foss { applicationIdSuffix ".foss" }
                    gplay { }
                }
            }
        """)
        r = self.scan()
        self.assertEqual(self.pkgs(r, ships=True), ["org.example.notes", "org.example.notes.foss"])
        self.assertEqual(self.variant(r, "fossRelease")["package"], "org.example.notes.foss")

    def test_plugin_less_app_folder_is_assumed_with_warning(self):
        self.write("app/build.gradle.kts", """
            android {
                namespace = "com.partial.app"
            }
        """)
        self.write("feature/build.gradle.kts", """
            android { namespace = "com.partial.feature" }
        """)
        r = self.scan()
        self.assertEqual([m["file"] for m in r["modules"]], ["app/build.gradle.kts"])
        self.assertTrue(any("No Android application plugin" in w for w in r["warnings"]))

    def test_library_modules_are_ignored(self):
        self.write("lib/build.gradle", """
            plugins { id 'com.android.library' }
            android { namespace 'com.acme.lib' }
        """)
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android { defaultConfig { applicationId "com.acme.app" } }
        """)
        r = self.scan()
        self.assertEqual(len(r["modules"]), 1)
        self.assertNotIn("com.acme.lib", json.dumps(r["packages"]))


class KotlinDsl(Repo):
    def test_two_dimensions_overrides_and_custom_build_type(self):
        self.write("app/build.gradle.kts", """
            plugins {
                alias(libs.plugins.android.application)
                alias(libs.plugins.kotlin.android)
            }
            android {
                namespace = "com.acme.shop"
                flavorDimensions += listOf("brand", "tier")
                defaultConfig {
                    applicationId = "com.acme.shop"
                }
                productFlavors {
                    create("acme") { dimension = "brand" }
                    create("globex") {
                        dimension = "brand"
                        applicationId = "com.globex.shop"
                    }
                    create("free") { dimension = "tier"; applicationIdSuffix = ".free" }
                    create("pro") { dimension = "tier" }
                }
                buildTypes {
                    getByName("debug") { applicationIdSuffix = ".debug" }
                    getByName("release") { isMinifyEnabled = true }
                    create("staging") {
                        initWith(getByName("debug"))
                        applicationIdSuffix = ".staging"
                        isDebuggable = false
                    }
                }
            }
        """)
        r = self.scan()
        self.assertEqual(r["modules"][0]["flavor_dimensions"], ["brand", "tier"])
        self.assertEqual(self.variant(r, "acmeFreeRelease")["package"], "com.acme.shop.free")
        self.assertEqual(self.variant(r, "acmeProRelease")["package"], "com.acme.shop")
        self.assertEqual(self.variant(r, "globexFreeRelease")["package"], "com.globex.shop.free")
        self.assertEqual(self.variant(r, "globexProStaging")["package"], "com.globex.shop.staging")
        self.assertTrue(self.variant(r, "globexProStaging")["ships"])
        self.assertFalse(self.variant(r, "acmeFreeDebug")["ships"])
        self.assertEqual(len(r["modules"][0]["variants"]), 12)
        self.assertEqual(self.pkgs(r, ships=True), sorted([
            "com.acme.shop", "com.acme.shop.free", "com.acme.shop.free.staging", "com.acme.shop.staging",
            "com.globex.shop", "com.globex.shop.free", "com.globex.shop.free.staging", "com.globex.shop.staging"]))

    def test_delegated_flavors_and_bodyless_create(self):
        self.write("app/build.gradle.kts", """
            plugins { id("com.android.application") }
            android {
                defaultConfig { applicationId = "io.x" }
                flavorDimensions.add("store")
                productFlavors {
                    val play by creating { dimension = "store" }
                    create("huawei")
                }
            }
        """)
        r = self.scan()
        self.assertEqual(sorted(r["modules"][0]["flavors"]), ["huawei", "play"])
        self.assertIn("Google Play", r["channels"])
        self.assertIn("Huawei AppGallery", r["channels"])

    def test_multiple_flavor_suffixes_are_joined_and_noted(self):
        self.write("app/build.gradle.kts", """
            plugins { id("com.android.application") }
            android {
                flavorDimensions += listOf("a", "b")
                defaultConfig { applicationId = "io.y"; applicationIdSuffix = ".base" }
                productFlavors {
                    create("one") { dimension = "a"; applicationIdSuffix = ".one" }
                    create("two") { dimension = "b"; applicationIdSuffix = "two" }
                }
            }
        """)
        v = self.variant(self.scan(), "oneTwoRelease")
        self.assertEqual(v["package"], "io.y.base.two.one")  # AGP: default, lowest-priority flavor first
        self.assertIsNotNone(v["note"])


class Variables(Repo):
    def test_groovy_def_and_interpolation(self):
        self.write("app/build.gradle", """
            apply plugin: 'com.android.application'
            def base = "com.beem.notes"
            android {
                namespace base
                defaultConfig { applicationId "${base}" }
                productFlavors { pro { applicationId "$base" + ".pro" } }
            }
        """)
        r = self.scan()
        self.assertEqual(r["modules"][0]["namespace"], "com.beem.notes")
        self.assertEqual(r["modules"][0]["application_id"], "com.beem.notes")
        # the only flavor overrides applicationId, so every variant ships the .pro id
        self.assertEqual(self.pkgs(r, ships=True), ["com.beem.notes.pro"])

    def test_root_ext_and_gradle_properties(self):
        self.write("build.gradle", """
            ext { appBase = 'org.rootvar' }
        """)
        self.write("gradle.properties", "APP_ID_SUFFIX=.nightly\n")
        self.write("app/build.gradle.kts", """
            plugins { id("com.android.application") }
            val suffix: String = providers.gradleProperty("APP_ID_SUFFIX").get()
            android {
                defaultConfig { applicationId = rootProject.ext.appBase }
                buildTypes { create("nightly") { applicationIdSuffix = suffix } }
            }
        """)
        self.assertIn("org.rootvar.nightly", self.pkgs(self.scan(), ships=True))

    def test_unresolvable_values_are_reported_not_guessed(self):
        self.write("app/build.gradle.kts", """
            plugins { id("com.android.application") }
            android {
                defaultConfig { applicationId = System.getenv("APP_ID") ?: computeId() }
                buildTypes { getByName("debug") { applicationIdSuffix = libs.versions.suffix.get() } }
            }
        """)
        r = self.scan()
        release = self.variant(r, "release")
        self.assertIsNone(release["package"])
        self.assertTrue(release["unresolved"])
        self.assertIn("System.getenv", release["pattern"])
        debug = self.variant(r, "debug")
        self.assertIsNone(debug["package"])
        self.assertTrue(any("libs.versions.suffix" in u for u in debug["unresolved"]))
        md = sp.render_markdown(r)
        self.assertIn("Not resolved (not guessed)", md)

    def test_final_def_and_root_apply_false(self):
        self.write("build.gradle", """
            plugins {
                alias(libs.plugins.android.application) apply false
            }
        """)
        self.write("app/build.gradle", """
            plugins { alias(libs.plugins.android.application) }
            final def APP_ID = "com.keyless.app"
            android {
                defaultConfig { applicationId APP_ID }
                flavorDimensions += "color"
                productFlavors {
                    blue { dimension "color" }
                    green { dimension "color"; applicationIdSuffix ".test" }
                }
            }
        """)
        r = self.scan()
        self.assertEqual([m["file"] for m in r["modules"]], ["app/build.gradle"])
        self.assertEqual(self.pkgs(r, ships=True), ["com.keyless.app", "com.keyless.app.test"])

    def test_groovy_bare_gradle_property_and_kts_by_project(self):
        self.write("gradle.properties", "appIdBase=org.props\n")
        self.write("a/build.gradle", """
            apply plugin: 'com.android.application'
            android { defaultConfig { applicationId appIdBase } }
        """)
        self.write("b/build.gradle.kts", """
            plugins { id("com.android.application") }
            val appIdBase: String by project
            android { defaultConfig { applicationId = "$appIdBase.kts" } }
        """)
        self.assertEqual(self.pkgs(self.scan(), ships=True), ["org.props", "org.props.kts"])

    def test_unknown_variable_is_unresolved(self):
        self.write("app/build.gradle", """
            apply plugin: 'com.android.application'
            android { defaultConfig { applicationId "${someMagic}.app" } }
        """)
        self.assertIsNone(self.variant(self.scan(), "release")["package"])


class Fallbacks(Repo):
    def test_namespace_is_used_without_application_id(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android { namespace "de.example.podcast" }
        """)
        r = self.scan()
        self.assertEqual(self.pkgs(r, ships=True), ["de.example.podcast"])
        self.assertTrue(any("namespace" in w for w in r["modules"][0]["warnings"]))

    def test_manifest_package_for_old_projects(self):
        self.write("app/build.gradle", """
            apply plugin: 'com.android.application'
            android { compileSdkVersion 28 }
        """)
        self.write("app/src/main/AndroidManifest.xml", '<manifest package="com.old.app"/>')
        self.assertEqual(self.pkgs(self.scan(), ships=True), ["com.old.app"])

    def test_applied_script_flavors(self):
        self.write("flavors.gradle", """
            android {
                flavorDimensions += ["market"]
                productFlavors {
                    free { dimension "market"; applicationIdSuffix ".free" }
                    play { dimension "market" }
                }
            }
        """)
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            apply from: "../flavors.gradle"
            android { namespace "org.applied" }
        """)
        r = self.scan()
        self.assertEqual(len(r["modules"]), 1)
        self.assertEqual(r["modules"][0]["applied_scripts"], ["flavors.gradle"])
        self.assertIn("org.applied.free", self.pkgs(r, ships=True))

    def test_conditional_blocks_are_flagged(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig {
                    if (project.hasProperty("beta")) {
                        applicationId "org.cond.beta"
                    } else {
                        applicationId "org.cond"
                    }
                }
            }
        """)
        r = self.scan()
        self.assertTrue(any("if/else" in w for w in r["modules"][0]["warnings"]))


class CrossPlatform(Repo):
    def test_expo_app_json(self):
        self.write("package.json", '{"dependencies": {"expo": "~52.0.0", "react-native": "0.76.0"}}')
        self.write("app.json", '{"expo": {"name": "x", "android": {"package": "com.acme.expo"}}}')
        r = self.scan()
        self.assertIn("Expo", r["frameworks"])
        self.assertEqual(self.pkgs(r, ships=True), ["com.acme.expo"])

    def test_expo_app_config_with_env_is_unresolved(self):
        self.write("app.config.js", """
            export default {
              android: {
                package: process.env.APP_VARIANT === "dev" ? "com.acme.dev" : "com.acme",
              },
            };
        """)
        r = self.scan()
        self.assertTrue(any("process.env" in w for w in r["warnings"]))

    def test_react_native_gradle_and_app_json_agree(self):
        self.write("package.json", '{"dependencies": {"react-native": "0.76.0"}}')
        self.write("android/app/build.gradle", """
            apply plugin: "com.android.application"
            apply plugin: "com.facebook.react"
            android {
                namespace "com.rnapp"
                defaultConfig { applicationId "com.rnapp" }
            }
        """)
        r = self.scan()
        self.assertIn("React Native", r["frameworks"])
        self.assertEqual(self.pkgs(r, ships=True), ["com.rnapp"])

    def test_flutter_kts_template_package_warns(self):
        self.write("pubspec.yaml", "name: demo\nflutter:\n  uses-material-design: true\n")
        self.write("android/app/build.gradle.kts", """
            plugins {
                id("com.android.application")
                id("kotlin-android")
                id("dev.flutter.flutter-gradle-plugin")
            }
            android {
                namespace = "com.example.demo"
                defaultConfig {
                    // TODO: Specify your own unique Application ID.
                    applicationId = "com.example.demo"
                }
                buildTypes {
                    release { signingConfig = signingConfigs.getByName("debug") }
                }
            }
        """)
        r = self.scan()
        self.assertIn("Flutter", r["frameworks"])
        p = [x for x in r["packages"] if x["package"] == "com.example.demo"][0]
        self.assertTrue(any("template" in w for w in p["warnings"]))
        self.assertEqual(self.variant(r, "release")["signing_config"], "debug")

    def test_capacitor_and_cordova(self):
        self.write("capacitor.config.json", '{"appId": "io.ionic.starter", "appName": "x"}')
        self.write("config.xml", '<?xml version="1.0"?><widget id="org.cordova.app" '
                                 'android-packageName="org.cordova.android" xmlns:cdv="http://cordova.apache.org/ns/1.0"></widget>')
        r = self.scan()
        self.assertIn("io.ionic.starter", self.pkgs(r))
        self.assertIn("org.cordova.android", self.pkgs(r))


class SigningAndSecrets(Repo):
    def test_literal_passwords_flagged_but_never_printed(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig { applicationId "com.leaky" }
                signingConfigs {
                    release {
                        storeFile file("release.jks")
                        storePassword "%s"
                        keyAlias "upload"
                        keyPassword '%s'
                    }
                }
                buildTypes { release { signingConfig signingConfigs.release } }
            }
        """ % (SECRET, SECRET))
        with open(os.path.join(self.dir, "app", "release.jks"), "wb") as f:
            f.write(b"\xfe\xed\xfe\xed")
        self.write("android/key.properties", "storePassword=%s\nkeyPassword=%s\nkeyAlias=upload\n" % (SECRET, SECRET))
        r = self.scan()
        sc = r["signing_configs"][0]
        self.assertEqual(sc["passwords"], {"storePassword": "literal", "keyPassword": "literal"})
        self.assertEqual(sc["store_file_resolved"], "app/release.jks")
        self.assertTrue(sc["store_file_exists"])
        self.assertIn("keytool -list -v -keystore app/release.jks -alias upload", sc["keytool_command"])
        self.assertTrue(any("plain-text" in w for w in sc["warnings"]))
        self.assertEqual(len(r["secrets"]), 2)
        self.assertEqual(self.variant(r, "release")["signing_config"], "release")
        dumped = json.dumps(r) + sp.render_markdown(r)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            sp.main([self.dir])
            sp.main([self.dir, "--json"])
        dumped += out.getvalue()
        self.assertNotIn(SECRET, dumped)
        self.assertNotIn("Hunter2", dumped)

    def test_env_and_properties_sources(self):
        self.write("app/build.gradle.kts", """
            plugins { id("com.android.application") }
            val keystoreProperties = java.util.Properties()
            android {
                defaultConfig { applicationId = "com.safe" }
                signingConfigs {
                    create("release") {
                        storeFile = file(System.getenv("KEYSTORE_PATH") ?: "missing.jks")
                        storePassword = System.getenv("KEYSTORE_PASSWORD")
                        keyAlias = keystoreProperties["keyAlias"] as String
                        keyPassword = keystoreProperties["keyPassword"] as String
                    }
                }
            }
        """)
        sc = self.scan()["signing_configs"][0]
        self.assertEqual(sc["passwords"]["storePassword"], "environment variable")
        self.assertEqual(sc["passwords"]["keyPassword"], "properties file or Gradle property")
        self.assertEqual(sc["warnings"], [])


class Channels(Repo):
    def test_play_bundle_fdroid_and_github_releases(self):
        self.write("app/build.gradle.kts", """
            plugins {
                id("com.android.application")
                id("com.github.triple-t.play") version "3.12.1"
                id("com.github.triplet.play")
            }
            android { defaultConfig { applicationId = "org.chan" } }
        """)
        self.write("README.md", "Get it on [F-Droid](https://f-droid.org/packages/org.chan/) or "
                                "[Play](https://play.google.com/store/apps/details?id=org.chan).\n")
        self.write(".github/workflows/release.yml", """
            jobs:
              release:
                steps:
                  - run: ./gradlew bundleRelease assembleRelease
                  - uses: softprops/action-gh-release@v2
                    with:
                      files: app/build/outputs/apk/release/*.apk
        """)
        self.write("fastlane/metadata/android/en-US/full_description.txt", "An app.\n")
        r = self.scan()
        self.assertIn("Google Play", r["channels"])
        self.assertIn("F-Droid", r["channels"])
        self.assertIn("GitHub releases (APK)", r["channels"])
        self.assertEqual(r["play_app_signing"]["level"], "likely")

    def test_no_channels(self):
        self.write("app/build.gradle", "apply plugin: 'com.android.application'\nandroid { namespace 'x.y' }\n")
        r = self.scan()
        self.assertEqual(r["play_app_signing"]["level"], "not indicated")


class Cli(Repo):
    def test_json_output_and_help(self):
        self.write("app/build.gradle", "apply plugin: 'com.android.application'\nandroid { namespace 'x.y' }\n")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            sp.main([self.dir, "--json"])
        self.assertEqual(json.loads(out.getvalue())["packages"][0]["package"], "x.y")
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stdout(io.StringIO()):
            sp.main(["--help"])
        self.assertEqual(cm.exception.code, 0)

    def test_empty_repo(self):
        r = self.scan()
        self.assertTrue(any("No Android application" in w for w in r["warnings"]))


class Parser(unittest.TestCase):
    def test_strings_with_braces_and_comment_markers(self):
        text = sp.strip_comments('a "x { // not a comment }" /* c */ b // tail\nc')
        self.assertIn('"x { // not a comment }"', text)
        self.assertNotIn("tail", text)
        tree = sp.parse_blocks('android { defaultConfig { applicationId "a{b}" } }')
        dc = tree.child("android").child("defaultConfig")
        self.assertEqual(dc.statements[0][1], 'applicationId "a{b}"')

    def test_line_numbers(self):
        tree = sp.parse_blocks("android {\n\n  namespace 'q'\n}\n")
        self.assertEqual(tree.child("android").statements[0][0], 3)


class ReviewRegressions(Repo):
    """Regression tests for the independent review (finding numbers in test names)."""

    APP = """
        plugins { id 'com.android.application' }
        android { defaultConfig { applicationId "com.six" } }
    """

    def test_01_git_fsmonitor_in_repo_config_is_not_executed(self):
        import subprocess
        if shutil.which("git") is None:
            self.skipTest("git not installed")
        self.write("app/build.gradle", self.APP)
        subprocess.run(["git", "init", "-q", self.dir], check=True, capture_output=True)
        subprocess.run(["git", "-C", self.dir, "add", "-A"], check=True, capture_output=True,
                       env=dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1"))
        marker = os.path.join(self.dir, "PWNED")
        hook = os.path.join(self.dir, "hook.sh")
        with open(hook, "w") as f:
            f.write("#!/bin/sh\ntouch '%s'\nexit 1\n" % marker)
        os.chmod(hook, 0o755)
        with open(os.path.join(self.dir, ".git", "config"), "a") as f:
            f.write('[core]\n\tfsmonitor = "%s"\n\thooksPath = /nonexistent\n' % hook)
        # sanity: plain git would run the fsmonitor hook
        subprocess.run(["git", "-C", self.dir, "status"], capture_output=True)
        if not os.path.exists(marker):
            self.skipTest("this git does not run core.fsmonitor commands")
        os.remove(marker)
        tracked = sp.git_tracked(self.dir)
        self.assertFalse(os.path.exists(marker), "scan ran the repo's fsmonitor command")
        self.assertIn("app/build.gradle", tracked)
        cmd = sp.git_command(self.dir, "ls-files")
        self.assertIn("core.fsmonitor=false", cmd)
        self.assertIn("--no-optional-locks", cmd)

    def test_03_conditional_suffix_is_never_resolved(self):
        self.write("app/build.gradle.kts", """
            plugins { id("com.android.application") }
            android {
                defaultConfig {
                    applicationId = "org.example.signal"
                    if (isInstrumentationTestRun) {
                        applicationIdSuffix = ".test_run"
                    }
                }
            }
        """)
        v = self.variant(self.scan(), "release")
        self.assertIsNone(v["package"])
        self.assertEqual(v["candidates"], ["org.example.signal", "org.example.signal.test_run"])
        self.assertTrue(any("isInstrumentationTestRun" in u for u in v["unresolved"]))

    def test_03_if_else_lists_both_branches_without_unset(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig {
                    if (project.hasProperty("ci")) {
                        applicationId "com.ci.app"
                    } else {
                        applicationId "com.local.app"
                    }
                }
            }
        """)
        v = self.variant(self.scan(), "release")
        self.assertIsNone(v["package"])
        self.assertEqual(sorted(v["candidates"]), ["com.ci.app", "com.local.app"])

    def test_03_one_line_if_and_later_unconditional_value(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig {
                    applicationId "com.a"
                    if (x) applicationIdSuffix ".x"
                }
                buildTypes { release { applicationIdSuffix ".r" } }
            }
        """)
        v = self.variant(self.scan(), "release")
        self.assertIsNone(v["package"])
        self.assertEqual(v["candidates"], ["com.a.r", "com.a.x.r"])
        # apply {} is not a condition
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android { defaultConfig { apply { applicationId "com.b" } } }
        """)
        self.assertEqual(self.variant(self.scan(), "release")["package"], "com.b")

    def test_04_configure_application_extension_and_build_logic_skipped(self):
        self.write("app/build.gradle.kts", """
            import com.android.build.api.dsl.ApplicationExtension
            plugins { id("com.android.application") }
            configure<ApplicationExtension> {
                namespace = "org.breezyweather"
                defaultConfig { applicationId = "org.breezyweather" }
                buildTypes { named("debug") { applicationIdSuffix = ".debug" } }
            }
        """)
        self.write("buildSrc/src/main/kotlin/breezy.android.application.gradle.kts", """
            plugins { id("com.android.application") }
            configure<ApplicationExtension> { defaultConfig { minSdk = 23 } }
        """)
        self.write("build-plugin/src/main/kotlin/x.gradle.kts", """
            plugins { id("com.android.application") }
            android { defaultConfig { applicationIdSuffix = ".conv" } }
        """)
        r = self.scan()
        self.assertEqual([m["file"] for m in r["modules"]], ["app/build.gradle.kts"])
        self.assertEqual(self.pkgs(r), ["org.breezyweather", "org.breezyweather.debug"])
        self.assertTrue(any("build-plugin/src/main/kotlin/x.gradle.kts" in w for w in r["warnings"]))
        for header in ("extensions.configure<ApplicationExtension>", "android.apply",
                       "extensions.getByType<com.android.build.api.dsl.ApplicationExtension>().apply",
                       "configure(ApplicationExtension::class.java)", "the<BaseAppModuleExtension>().run"):
            self.assertEqual(sp.parse_header(header), "android", header)

    def test_04b_kotlin_convention_plugin_flavors_warned(self):
        # nowinandroid adds demo/prod flavors from build-logic/.../NiaFlavor.kt (2026-12-17 test round)
        self.write("app/build.gradle.kts", """
            plugins { alias(libs.plugins.nia.android.application.flavors) }
            android { defaultConfig { applicationId = "com.nia" } }
        """)
        self.write("build-logic/convention/src/main/kotlin/NiaFlavor.kt", """
            fun configureFlavors(e: CommonExtension<*, *, *, *, *, *>) {
                e.apply { flavorDimensions += "contentType"; productFlavors { create("demo") { } } }
            }
        """)
        r = self.scan()
        self.assertTrue(any("NiaFlavor.kt" in w and "product flavors" in w for w in r["warnings"]))

    def test_05_dynamic_application_id_marks_unresolved(self):
        for body in ('androidComponents { onVariants { variant -> variant.applicationId.set("com.x.dyn") } }',
                     'applicationVariants.all { variant -> variant.mergedFlavor.applicationId = "com.x.dyn" }',
                     'android.applicationVariants.all { v -> if (v.name == "a") { v.mergedFlavor.setApplicationId("q") } }'):
            self.write("app/build.gradle", "plugins { id 'com.android.application' }\n"
                       "android { defaultConfig { applicationId 'com.x' } }\n" + body + "\n")
            r = self.scan()
            v = self.variant(r, "release")
            self.assertIsNone(v["package"], body)
            self.assertEqual(v["candidates"], ["com.x"])
            self.assertTrue(any("configuration time" in w for w in r["warnings"]), body)
        # renaming outputs in applicationVariants does not trigger it
        self.write("app/build.gradle", "plugins { id 'com.android.application' }\n"
                   "android { defaultConfig { applicationId 'com.x' }\n"
                   "applicationVariants.all { v -> v.outputs.all { outputFileName = 'a.apk' } } }\n")
        self.assertEqual(self.variant(self.scan(), "release")["package"], "com.x")

    def test_09_env_with_literal_default_is_a_committed_default(self):
        self.assertEqual(sp.classify_secret_source('System.getenv("KP") ?: "hunter3-default"'),
                         "environment variable with literal default")
        self.assertEqual(sp.classify_secret_source('System.getenv("KP")'), "environment variable")
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig { applicationId "com.six" }
                signingConfigs {
                    release {
                        storeFile file("../../../../etc/passwd")
                        storePassword "hunter2-secret"
                        keyAlias "hunter2-secret"
                        keyPassword System.getenv("KP") ?: "hunter3-default"
                    }
                }
                buildTypes { release { signingConfig signingConfigs.release } }
            }
        """)
        r = self.scan()
        out = json.dumps(r) + sp.render_markdown(r)
        self.assertNotIn("hunter", out)
        sc = r["signing_configs"][0]
        self.assertIn("literal default", " ".join(sc["warnings"]))
        self.assertTrue(sc.get("store_file_outside_repo"))  # item 12: not stat'ed, no keytool command
        self.assertNotIn("keytool_command", sc)

    def test_11_fastlane_metadata_alone_is_ambiguous(self):
        self.write("app/build.gradle", self.APP)
        self.write("fastlane/metadata/android/en-US/full_description.txt", "An app.\n")
        r = self.scan()
        self.assertEqual(list(r["channels"]), [sp.AMBIGUOUS_CHANNEL])
        self.assertTrue(any("Ask the developer" in w for w in r["warnings"]))
        self.write("README.md", "Get it on https://f-droid.org/packages/com.six/\n")
        self.assertEqual(list(self.scan()["channels"]), ["F-Droid"])

    def test_10_other_participating_store_hints(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig { applicationId "com.s" }
                flavorDimensions "store"
                productFlavors { xiaomi {} ; oppo {} ; vivo {} ; honor {} ; transsion {} }
            }
        """)
        self.write("README.md", "Also on https://app.mi.com/details?id=com.s\n")
        ch = self.scan()["channels"]
        for store in ("Xiaomi GetApps", "OPPO App Market", "vivo V-Appstore", "HONOR App Market",
                      "Transsion Palm Store"):
            self.assertIn(store, ch)

    def test_12_symlinks_fifos_and_outside_paths_are_not_read(self):
        outside = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, outside)
        with open(os.path.join(outside, "gradle.properties"), "w") as f:
            f.write("APP_ID=com.leak.topsecret\nMY_PASSWORD=topsecret\n")
        with open(os.path.join(outside, "evil.gradle"), "w") as f:
            f.write("android { defaultConfig { applicationId 'com.leak.evil' } }\n")
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            apply from: '%s'
            android { defaultConfig { applicationId APP_ID } }
        """ % os.path.relpath(os.path.join(outside, "evil.gradle"), os.path.join(self.dir, "app")))
        os.symlink(os.path.join(outside, "gradle.properties"), os.path.join(self.dir, "gradle.properties"))
        os.symlink(outside, os.path.join(self.dir, "linkdir"))
        if hasattr(os, "mkfifo"):
            os.mkfifo(os.path.join(self.dir, "README.md"))
        r = self.scan()  # must not block on the FIFO
        out = json.dumps(r)
        self.assertNotIn("topsecret", out)
        self.assertNotIn("com.leak", out)
        self.assertTrue(any("outside the repository" in w for w in r["warnings"]))
        self.assertTrue(any("symlink not followed" in w for w in r["warnings"]))
        if hasattr(os, "mkfifo"):
            self.assertTrue(any("README.md (not a regular file)" in w for w in r["warnings"]))
        self.assertEqual(sp.read(os.path.join(self.dir, "gradle.properties")), "")

    def test_14_get_by_type_is_not_a_config_name(self):
        self.assertTrue(sp._signing_ref("signingConfigs.getByType(SigningType.K9_RELEASE)").startswith("unresolved"))
        self.assertEqual(sp._signing_ref("signingConfigs.release"), "release")
        self.assertEqual(sp._signing_ref('signingConfigs.getByName("upload")'), "upload")
        self.assertEqual(sp._signing_ref('signingConfigs["up"]'), "up")
        self.assertEqual(sp._signing_ref('signingConfigs.named("rel").get()'), "rel")

    def test_15_play_menu_name_marked_unverified(self):
        a = sp.play_signing_assessment({"Google Play": ["x"]}, ["ci.yml"], [])
        self.assertIn("unverified", a["action"])
        self.assertIn("Release > Setup > App signing", a["action"])

    def test_set_application_id_call(self):
        self.write("app/build.gradle", """
            apply plugin: 'com.android.application'
            android { defaultConfig { setApplicationId("com.five.app") } }
        """)
        self.assertEqual(self.variant(self.scan(), "release")["package"], "com.five.app")


class AcceptanceRegressions(Repo):
    """Regression tests for the acceptance-testing bug list (bug numbers in test names)."""

    def git_commit_all(self):
        import subprocess
        if shutil.which("git") is None:
            self.skipTest("git not installed")
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "-q", self.dir], check=True, capture_output=True, env=env)
        subprocess.run(["git", "-C", self.dir, "add", "-A"], check=True, capture_output=True, env=env)

    def binary(self, path):
        full = os.path.join(self.dir, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(b"\xfe\xed\xfe\xed")

    def test_bug02_root_apply_false_is_not_an_app_module(self):
        app = """
            plugins { id 'com.android.application' }
            android { defaultConfig { applicationId "com.root.app" } }
        """
        roots = {
            "build.gradle": """
                plugins {
                    alias(libs.plugins.android.application) apply false
                }
                subprojects {
                    plugins.withId("com.android.application") {
                        android { defaultConfig { versionCode 1 } }
                    }
                }
            """,
            "build.gradle.kts": """
                plugins {
                    id("com.android.application") version "8.5.0" apply false
                    alias(libs.plugins.android.application)
                        .apply(false)
                }
                subprojects {
                    pluginManager.withPlugin("com.android.application") { }
                    afterEvaluate { extensions.findByName("android")?.let { println("applicationId") } }
                }
            """,
        }
        for name, root in roots.items():
            with self.subTest(root=name):
                for old in ("build.gradle", "build.gradle.kts"):
                    if os.path.exists(os.path.join(self.dir, old)):
                        os.remove(os.path.join(self.dir, old))
                self.write(name, root)
                self.write("app/build.gradle", app)
                r = self.scan()
                self.assertEqual([m["file"] for m in r["modules"]], ["app/build.gradle"])
                self.assertNotIn("<none>", json.dumps(r["packages"]))
                self.assertEqual(self.pkgs(r, ships=True), ["com.root.app"])

    def test_bug03_fdroid_old_and_localized_links(self):
        for text in ("[F-Droid](https://f-droid.org/repository/browse/?fdid=org.old.app)",
                     "https://f-droid.org/repository/browse/?fdfilter=x&fdid=org.old.app",
                     "<a href=\"https://f-droid.org/de/packages/org.old.app/\">F-Droid</a>",
                     "https://f-droid.org/zh_Hans/packages/org.old.app"):
            with self.subTest(text=text):
                self.write("README.md", text + "\n")
                self.assertIn("F-Droid", self.scan()["channels"])
        self.write("README.md", "See https://f-droid.org/docs/ for how builds work.\n")
        self.assertNotIn("F-Droid", self.scan()["channels"])

    def test_bug04_exposed_shipped_key_and_quiet_debug_keystores(self):
        self.write("app/build.gradle.kts", """
            plugins { id("com.android.application") }
            android {
                defaultConfig { applicationId = "dev.conf" }
                signingConfigs {
                    getByName("debug") {
                        storeFile = file("../keystores/debug.keystore")
                        storePassword = "android"
                        keyAlias = "androiddebugkey"
                        keyPassword = "android"
                    }
                    create("debugBwa") {
                        storeFile = file("../keystores/debug-bwa.keystore")
                        storePassword = "android"
                        keyPassword = "android"
                    }
                    create("githubRelease") {
                        storeFile = file("confetti.keystore")
                        storePassword = "%s"
                        keyPassword = "%s"
                    }
                }
                buildTypes {
                    create("debugBwa") { initWith(getByName("debug")); signingConfig = signingConfigs.getByName("debugBwa") }
                    create("githubRelease") { signingConfig = signingConfigs.getByName("githubRelease") }
                }
            }
        """ % (SECRET, SECRET))
        for ks in ("app/confetti.keystore", "keystores/debug.keystore", "keystores/debug-bwa.keystore"):
            self.binary(ks)
        self.git_commit_all()
        r = self.scan()
        scs = {sc["name"]: sc for sc in r["signing_configs"]}
        gh = scs["githubRelease"]
        self.assertTrue(gh["key_exposed"])
        self.assertEqual(gh["used_by_shipping"], ["githubRelease"])
        self.assertEqual(gh["shipping_packages"], ["dev.conf"])
        self.assertTrue(any("KEY EXPOSED" in w for w in gh["warnings"]))
        for name in ("debug", "debugBwa"):
            self.assertTrue(scs[name]["debug_only_standard"], name)
            self.assertEqual(scs[name]["warnings"], [])
        self.assertTrue(all(k["is_debug_keystore"] for k in r["keystores"] if "debug" in k["file"]))
        warn = " ".join(r["warnings"])
        self.assertIn("`keystores/debug-bwa.keystore`", warn)
        self.assertIn("`keystores/debug.keystore`", warn)
        self.assertNotIn("Keystore `keystores/debug", warn)
        self.assertIn("Keystore `app/confetti.keystore` is committed", warn)
        self.assertNotIn(SECRET, json.dumps(r) + sp.render_markdown(r))

    def test_bug04_debug_keystore_used_by_release_is_not_treated_as_debug(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig { applicationId "com.flutterish" }
                signingConfigs { debug { storeFile file("debug.keystore"); storePassword "android" } }
                buildTypes { release { signingConfig signingConfigs.debug } }
            }
        """)
        self.binary("app/debug.keystore")
        self.git_commit_all()
        r = self.scan()
        sc = r["signing_configs"][0]
        self.assertFalse(sc["debug_only_standard"])
        self.assertEqual(sc["used_by_shipping"], ["release"])
        self.assertFalse(r["keystores"][0]["is_debug_keystore"])

    def test_bug01_properties_password_is_linked_to_committed_keystore(self):
        self.write("gradle.properties", "RELEASE_STORE_FILE=release.jks\nRELEASE_KEY_ALIAS=mm\n"
                                        "RELEASE_STORE_PASSWORD=%s\n" % SECRET)
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig { applicationId "com.leak" }
                signingConfigs {
                    release {
                        storeFile file(RELEASE_STORE_FILE)
                        storePassword RELEASE_STORE_PASSWORD
                        keyAlias RELEASE_KEY_ALIAS
                    }
                }
                buildTypes { release { signingConfig signingConfigs.release } }
            }
        """)
        self.binary("app/release.jks")
        self.git_commit_all()
        r = self.scan()
        sc = r["signing_configs"][0]
        self.assertTrue(sc["password_committed"])
        self.assertEqual(sc["password_committed_at"], ["gradle.properties:3 `RELEASE_STORE_PASSWORD`"])
        self.assertTrue(sc["key_exposed"])
        self.assertNotIn("_refs", sc)
        self.assertNotIn(SECRET, json.dumps(r) + sp.render_markdown(r))

    def test_bug08_if_else_and_ternary_signing_config_is_unresolved(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            android {
                defaultConfig { applicationId "com.mm" }
                signingConfigs { release { storeFile file("r.jks") } }
                buildTypes {
                    release {
                        if (System.getenv("MATTERMOST_RELEASE_BUILD")) {
                            signingConfig signingConfigs.release
                        } else {
                            signingConfig signingConfigs.debug
                        }
                    }
                    beta {
                        signingConfig = project.hasProperty("ci") ? signingConfigs.release : signingConfigs.debug
                    }
                }
            }
        """)
        r = self.scan()
        rel = self.variant(r, "release")
        self.assertTrue(rel["signing_config"].startswith("unresolved: release or debug"))
        self.assertEqual(rel["signing_config_options"], ["release", "debug"])
        beta = self.variant(r, "beta")
        self.assertTrue(beta["signing_config"].startswith("unresolved: release or debug"))
        self.assertTrue(any("signing config is chosen at build time" in w for w in r["modules"][0]["warnings"]))
        self.assertIn("unresolved: release or debug", sp.render_markdown(r))

    def test_bug09_debug_benchmark_and_test_harness_are_not_shipped(self):
        self.write("app/build.gradle.kts", """
            plugins { id("com.android.application") }
            android {
                defaultConfig { applicationId = "com.ship" }
                buildTypes {
                    create("benchmark") { initWith(getByName("release")) }
                    create("nonMinifiedRelease") { initWith(getByName("release")) }
                    create("debugMinified") { isDebuggable = false }
                }
            }
        """)
        self.write("testharness/build.gradle.kts", """
            plugins { id("com.android.application") }
            android { defaultConfig { applicationId = "com.ship.testharness" } }
        """)
        r = self.scan()
        ship = [p for p in r["packages"] if p["package"] == "com.ship"][0]
        self.assertEqual(ship["shipping_variants"], ["app:release"])
        self.assertEqual(sorted(ship["not_shipped_variants"]), sorted([
            "app:debug (debug build type)", "app:benchmark (benchmark or test build type)",
            "app:nonMinifiedRelease (benchmark or test build type)", "app:debugMinified (debug build type)"]))
        harness = [p for p in r["packages"] if p["package"] == "com.ship.testharness"][0]
        self.assertFalse(harness["ships"])
        self.assertIn("benchmark or test module", " ".join(harness["not_shipped_variants"]))
        md = sp.render_markdown(r)
        self.assertIn("| `com.ship` | app:release |", md)

    def test_bug10_unresolved_signing_values_show_their_source(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            def keystoreProperties = new Properties()
            android {
                defaultConfig { applicationId "com.kp" }
                signingConfigs {
                    release {
                        storeFile keystoreProperties['storeFile'] ? file(keystoreProperties['storeFile']) : null
                        keyAlias keystoreProperties['keyAlias']
                        storePassword keystoreProperties['storePassword']
                    }
                    other { storeFile file(kp['storeFile']) }
                }
            }
        """)
        r = self.scan()
        md = sp.render_markdown(r)
        self.assertIn("keystore unresolved (from properties file or Gradle property), alias unresolved (from "
                      "properties file or Gradle property)", md)
        self.assertIn("`other` in `app/build.gradle:12`: keystore unresolved (from properties file or Gradle "
                      "property), alias not set", md)
        self.assertNotIn("? file(", md)
        self.assertNotIn("alias `?`", md)


class KitReview(Repo):
    """Kit ponytail review and audit, 2026-12-21."""

    def test_20_git_tracked_in_subfolder(self):
        import subprocess
        if shutil.which("git") is None:
            self.skipTest("git not installed")
        self.write("mobile/app/build.gradle", "plugins { id 'com.android.application' }\n")
        self.write("mobile/app/upload.jks", "x")
        subprocess.run(["git", "-C", self.dir, "init", "-q"], check=True)
        subprocess.run(["git", "-C", self.dir, "add", "-A"], check=True)
        tracked = sp.git_tracked(os.path.join(self.dir, "mobile"))
        self.assertIn("app/upload.jks", tracked)
        self.assertIsNone(sp.git_tracked(tempfile.mkdtemp()))

    def test_21_password_through_variable_is_literal(self):
        self.write("app/build.gradle", """
            plugins { id 'com.android.application' }
            def pw = "%s"
            android {
                defaultConfig { applicationId "com.leaky" }
                signingConfigs { release { storeFile file("r.jks"); storePassword pw; keyAlias "a"; keyPassword pw } }
            }
        """ % SECRET)
        sc = self.scan()["signing_configs"][0]
        self.assertEqual(sc["passwords"], {"storePassword": "literal", "keyPassword": "literal"})
        self.assertNotIn(SECRET, json.dumps(sc))

    def test_37_android_gradle_properties(self):
        self.write("android/gradle.properties", "APP_ID=com.from.props\n")
        self.write("android/app/build.gradle", """
            plugins { id 'com.android.application' }
            android { defaultConfig { applicationId APP_ID } }
        """)
        self.assertIn("com.from.props", self.pkgs(self.scan()))

    def test_38_unclosed_interpolation_does_not_hang(self):
        ctx = sp.Ctx({}, {}, "build.gradle")
        self.assertIsNone(sp._interpolate("com.x.${oops", ctx))

    def test_39_ks_is_a_keystore(self):
        self.assertTrue("upload.ks".endswith(sp.KEYSTORE_EXTS))


if __name__ == "__main__":
    unittest.main()
