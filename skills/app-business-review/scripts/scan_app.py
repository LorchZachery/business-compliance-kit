#!/usr/bin/env python3
"""Scan an app repo (iOS, Android, React Native/Expo, Flutter, web) and print a data inventory.

Usage:
  python3 scan_app.py <repo>          readable markdown
  python3 scan_app.py <repo> --json   machine-readable JSON

Finds: platforms, dependencies, known third-party SDKs (analytics, ads, crash, payments,
auth, AI, maps, push, ...), iOS permission strings (flags vague ones), Android permissions
(flags sensitive ones), PrivacyInfo.xcprivacy and required-reason API use, account-deletion
code, launch-hygiene problems (seed data, test OTPs, placeholder text, http:// URLs), and
the public page URLs the app links to.

Standard library only (Python 3.8+). Every item is a lead with file:line evidence:
confirm it by reading the cited code before reporting it.
"""
import argparse
import bisect
import functools
import json
import os
import plistlib
import re
import sys

SKIP_DIRS = {".git", "node_modules", "Pods", "build", "dist", ".build", "DerivedData", ".gradle",
             ".venv", "venv", "env", "__pycache__", ".next", ".expo", ".dart_tool", "vendor",
             "Carthage", ".idea", ".vscode", "coverage", ".turbo", "out", "target", "site-packages",
             ".svelte-kit", ".nuxt", ".output", ".cache"}
LOCKFILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "Podfile.lock", "Package.resolved",
             "pubspec.lock", "poetry.lock", "Cargo.lock", "go.sum", "composer.lock", "Gemfile.lock",
             "bun.lockb", "uv.lock"}
CODE_EXT = {".swift", ".m", ".mm", ".h", ".c", ".cpp", ".kt", ".java", ".dart", ".js", ".jsx",
            ".ts", ".tsx", ".mjs", ".cjs", ".py", ".rb", ".go", ".vue", ".svelte", ".sql",
            ".prisma", ".graphql", ".php", ".cs"}
# No ".env": env files hold secrets (".env.example" is still read).
CONFIG_EXT = {".json", ".plist", ".xml", ".yaml", ".yml", ".toml", ".html", ".md", ".strings",
              ".example", ".properties", ".gradle", ".kts", ".txt"}
APPLE_EXT = {".swift", ".m", ".mm", ".h", ".c", ".cpp"}
MAX_BYTES = 1_500_000

# Inventory data types: key -> (App Store privacy label type, PrivacyInfo.xcprivacy key suffix,
# Google Play Data safety type). Manifest key = "NSPrivacyCollectedDataType" + suffix.
DATA_TYPES = {
    "name": ("Name", "Name", "Personal info > Name"),
    "email": ("Email Address", "EmailAddress", "Personal info > Email address"),
    "phone": ("Phone Number", "PhoneNumber", "Personal info > Phone number"),
    "date_of_birth": ("Other Data Types", "OtherDataTypes", "Personal info > Other info"),
    "user_id": ("User ID", "UserID", "Personal info > User IDs"),
    "device_id": ("Device ID", "DeviceID", "Device or other IDs"),
    "precise_location": ("Precise Location", "PreciseLocation", "Location > Precise location"),
    "coarse_location": ("Coarse Location", "CoarseLocation", "Location > Approximate location"),
    "photos_videos": ("Photos or Videos", "PhotosorVideos", "Photos and videos"),
    "audio": ("Audio Data", "AudioData", "Audio files > Voice or sound recordings"),
    "contacts": ("Contacts", "Contacts", "Contacts"),
    "calendar": ("Other Data Types", "OtherDataTypes", "Calendar > Calendar events"),
    "messages": ("Emails or Text Messages", "EmailsOrTextMessages", "Messages > Other in-app messages"),
    "user_content": ("Other User Content", "OtherUserContent", "App activity > Other user-generated content"),
    "customer_support": ("Customer Support", "CustomerSupport", "Messages > Other in-app messages"),
    "health": ("Health", "Health", "Health and fitness > Health info"),
    "fitness": ("Fitness", "Fitness", "Health and fitness > Fitness info"),
    "sensitive_info": ("Sensitive Info", "SensitiveInfo", "Personal info > Race and ethnicity / Political or religious beliefs / Sexual orientation"),
    "payment_info": ("Payment Info", "PaymentInfo", "Financial info > User payment info"),
    "purchase_history": ("Purchase History", "PurchaseHistory", "Financial info > Purchase history"),
    "product_interaction": ("Product Interaction", "ProductInteraction", "App activity > App interactions"),
    "advertising_data": ("Advertising Data", "AdvertisingData", "App activity > Other actions"),
    "installed_apps": ("Other Data Types", "OtherDataTypes", "App activity > Installed apps"),
    "files_docs": ("Other User Content", "OtherUserContent", "Files and docs"),
    "crash_data": ("Crash Data", "CrashData", "App info and performance > Crash logs"),
    "performance_data": ("Performance Data", "PerformanceData", "App info and performance > Diagnostics"),
}

# SDK category -> (data it usually collects, App Store purpose, Play purpose, Play "shared")
CATEGORY = {
    "analytics": (["product_interaction", "device_id", "coarse_location"], "Analytics", "Analytics", False),
    "ads_attribution": (["device_id", "advertising_data", "product_interaction", "coarse_location"], "Third-Party Advertising", "Advertising or marketing", True),
    "crash_replay": (["crash_data", "performance_data", "device_id"], "App Functionality", "Analytics", False),
    "session_replay": (["product_interaction", "user_content", "device_id"], "Analytics", "Analytics", False),
    "payments_iap": (["purchase_history"], "App Functionality", "App functionality", False),
    "payments_card": (["payment_info", "purchase_history"], "App Functionality", "App functionality", False),
    "auth": (["user_id", "email"], "App Functionality", "Account management", False),
    "backend": (["user_id"], "App Functionality", "App functionality", False),
    "llm_ai": (["user_content"], "App Functionality", "App functionality", False),
    "location": (["precise_location"], "App Functionality", "App functionality", False),
    "maps": ([], "App Functionality", "App functionality", False),
    "push": (["device_id"], "App Functionality", "Developer communications", False),
    "marketing": (["email", "device_id", "product_interaction"], "Developer's Advertising or Marketing", "Advertising or marketing", False),
    "support_chat": (["name", "email", "customer_support"], "App Functionality", "App functionality", False),
    "messaging": (["messages", "user_content"], "App Functionality", "App functionality", False),
    "sms": (["phone"], "App Functionality", "Account management", False),
    "realtime_av": ([], "App Functionality", "App functionality", False),
    "email": (["email"], "App Functionality", "Developer communications", False),
    "media": (["photos_videos"], "App Functionality", "App functionality", False),
    "contacts": (["contacts"], "App Functionality", "App functionality", False),
    "health": (["health", "fitness"], "App Functionality", "App functionality", False),
}
# SDKs that collect for the vendor's own purpose; their data belongs in the SDK's own privacy manifest.
SDK_OWN = {"analytics", "ads_attribution", "crash_replay", "session_replay", "push", "marketing"}

# (substrings of the dependency name with non-alphanumerics removed; "=x" means exact match,
#  display name, vendor, category, note)
SDKS = [
    (["firebaseanalytics"], "Firebase Analytics", "Google", "analytics", "Collects app-instance ID and IP-derived location; link to user if you call setUserId."),
    (["=firebase", "firebaseiossdk"], "Firebase (check imported products)", "Google", "analytics", "One package, many products: read the imports (Analytics, Crashlytics, Messaging, Auth, Firestore)."),
    (["=reactga", "=reactga4", "googleanalytics", "gtag"], "Google Analytics", "Google", "analytics", ""),
    (["mixpanel"], "Mixpanel", "Mixpanel", "analytics", ""),
    (["amplitude"], "Amplitude", "Amplitude", "analytics", ""),
    (["segmentanalytics", "segmentio", "analyticsreactnative"], "Segment", "Segment", "analytics", "Forwards data to every destination you enable: list them."),
    (["posthog"], "PostHog", "PostHog", "analytics", "If session replay is on, mask inputs and images."),
    (["vercelanalytics", "vercelspeedinsights"], "Vercel Analytics", "Vercel", "analytics", ""),
    (["appcenteranalytics"], "App Center Analytics", "Microsoft", "analytics", ""),
    (["flurry"], "Flurry", "Yahoo", "analytics", ""),
    (["telemetrydeck"], "TelemetryDeck", "TelemetryDeck", "analytics", ""),
    (["googlemobileads", "playservicesads", "admob"], "Google AdMob / Ad ID", "Google", "ads_attribution", "Needs ATT on iOS for personalized ads and the Play Advertising ID declaration."),
    (["=facebook", "fbsdk", "facebooksdk", "facebookiossdk", "facebookandroidsdk", "facebookappevents", "facebookcore", "reactfacebookpixel", "metapixel"], "Meta (Facebook) SDK", "Meta", "ads_attribution", "Auto-logs app events to Meta by default; disable until consent."),
    (["appsflyer"], "AppsFlyer", "AppsFlyer", "ads_attribution", ""),
    (["=adjust", "reactnativeadjust", "adjustsdk", "adjustandroid"], "Adjust", "Adjust", "ads_attribution", ""),
    (["=branch", "reactnativebranch", "iobranchsdk", "branchsdk"], "Branch", "Branch", "ads_attribution", ""),
    (["kochava"], "Kochava", "Kochava", "ads_attribution", ""),
    (["singularsdk", "singularreactnative"], "Singular", "Singular", "ads_attribution", ""),
    (["applovin"], "AppLovin", "AppLovin", "ads_attribution", ""),
    (["unityads"], "Unity Ads", "Unity", "ads_attribution", ""),
    (["ironsource"], "ironSource", "Unity", "ads_attribution", ""),
    (["tiktokbusiness", "tiktokpixel"], "TikTok SDK", "TikTok", "ads_attribution", ""),
    (["sentry"], "Sentry", "Sentry", "crash_replay", "If Session Replay is on it records screens: mask text and images."),
    (["crashlytics"], "Firebase Crashlytics", "Google", "crash_replay", ""),
    (["bugsnag"], "Bugsnag", "SmartBear", "crash_replay", ""),
    (["datadog"], "Datadog", "Datadog", "crash_replay", ""),
    (["newrelic"], "New Relic", "New Relic", "crash_replay", ""),
    (["instabug"], "Instabug", "Instabug", "crash_replay", ""),
    (["rollbar"], "Rollbar", "Rollbar", "crash_replay", ""),
    (["logrocket"], "LogRocket", "LogRocket", "session_replay", "Records sessions: mask PII."),
    (["fullstory"], "FullStory", "FullStory", "session_replay", "Records sessions: mask PII."),
    (["hotjar"], "Hotjar", "Contentsquare", "session_replay", "Records sessions: mask PII."),
    (["microsoftclarity", "reactnativeclarity"], "Microsoft Clarity", "Microsoft", "session_replay", "Records sessions: mask PII."),
    (["smartlook"], "Smartlook", "Cisco", "session_replay", "Records sessions: mask PII."),
    (["uxcam"], "UXCam", "UXCam", "session_replay", "Records sessions: mask PII."),
    (["revenuecat", "reactnativepurchases", "purchasesflutter", "purchasesios", "purchaseshybrid"], "RevenueCat", "RevenueCat", "payments_iap", ""),
    (["reactnativeiap", "inapppurchase", "expoinapppurchases", "androidbillingclient", "billingclient"], "Store in-app purchases", "Apple / Google", "payments_iap", ""),
    (["adapty"], "Adapty", "Adapty", "payments_iap", ""),
    (["qonversion"], "Qonversion", "Qonversion", "payments_iap", ""),
    (["superwall"], "Superwall", "Superwall", "payments_iap", ""),
    (["stripe"], "Stripe", "Stripe", "payments_card", "Digital goods sold inside iOS/Android apps usually must use in-app purchase (check current storefront rules)."),
    (["braintree"], "Braintree", "PayPal", "payments_card", ""),
    (["paypal"], "PayPal", "PayPal", "payments_card", ""),
    (["firebaseauth"], "Firebase Auth", "Google", "auth", ""),
    (["googlesignin", "playservicesauth"], "Google Sign-In", "Google", "auth", "Third-party login: iOS Guideline 4.8 needs an equivalent privacy-focused option."),
    (["appleauthentication", "signinwithapple", "applesignin"], "Sign in with Apple", "Apple", "auth", ""),
    (["auth0"], "Auth0", "Okta", "auth", ""),
    (["clerk"], "Clerk", "Clerk", "auth", ""),
    (["nextauth"], "Auth.js / NextAuth", "(self-hosted)", "auth", ""),
    (["stytch"], "Stytch", "Stytch", "auth", ""),
    (["supabase"], "Supabase", "Supabase", "backend", "Data stored depends on your tables: read the schema/migrations."),
    (["firebasefirestore", "cloudfirestore", "firebasedatabase", "firebasestorage"], "Firebase database/storage", "Google", "backend", "Data stored depends on your collections."),
    (["awsamplify", "=amplify"], "AWS Amplify", "Amazon", "backend", ""),
    (["appwrite"], "Appwrite", "Appwrite", "backend", ""),
    (["openai"], "OpenAI API", "OpenAI", "llm_ai", "User content sent to the model provider: disclose it; check retention/training settings."),
    (["anthropic"], "Anthropic API", "Anthropic", "llm_ai", "User content sent to the model provider: disclose it."),
    (["googlegenai", "generativeai", "generativelanguage", "vertexai", "firebaseai"], "Google Gemini / Vertex AI", "Google", "llm_ai", "User content sent to the model provider: disclose it."),
    (["mistralai"], "Mistral API", "Mistral AI", "llm_ai", ""),
    (["=cohere", "cohereai"], "Cohere API", "Cohere", "llm_ai", ""),
    (["groq"], "Groq API", "Groq", "llm_ai", ""),
    (["=replicate"], "Replicate", "Replicate", "llm_ai", ""),
    (["bedrockruntime"], "AWS Bedrock", "Amazon", "llm_ai", ""),
    (["langchain"], "LangChain", "(see model provider)", "llm_ai", "Find which model provider it calls."),
    (["=ai", "aisdkopenai", "aisdkanthropic"], "Vercel AI SDK", "(see model provider)", "llm_ai", "Find which model provider it calls."),
    (["elevenlabs"], "ElevenLabs", "ElevenLabs", "llm_ai", "Voice data."),
    (["deepgram"], "Deepgram", "Deepgram", "llm_ai", "Voice data."),
    (["assemblyai"], "AssemblyAI", "AssemblyAI", "llm_ai", "Voice data."),
    (["expolocation", "geolocator", "reactnativegeolocation", "reactnativecommunitygeolocation", "playserviceslocation", "backgroundgeolocation"], "Location library", "(on device)", "location", "Collected only if coordinates leave the device: check what you send to your server."),
    (["reactnativemaps", "googlemaps", "mapboxgl", "mapboxmaps", "rnmapbox", "maplibre", "playservicesmaps"], "Maps SDK", "(map provider)", "maps", "Maps alone don't collect location for you; check if you store coordinates."),
    (["firebasemessaging"], "Firebase Cloud Messaging", "Google", "push", ""),
    (["onesignal"], "OneSignal", "OneSignal", "push", ""),
    (["exponotifications"], "Expo Notifications", "Expo", "push", ""),
    (["braze", "appboy"], "Braze", "Braze", "marketing", ""),
    (["customerio"], "Customer.io", "Customer.io", "marketing", ""),
    (["klaviyo"], "Klaviyo", "Klaviyo", "marketing", ""),
    (["intercom"], "Intercom", "Intercom", "support_chat", ""),
    (["zendesk"], "Zendesk", "Zendesk", "support_chat", ""),
    (["streamchat", "getstream"], "Stream Chat", "Stream", "messaging", "User messaging = UGC duties (report, block, moderation)."),
    (["sendbird"], "Sendbird", "Sendbird", "messaging", "User messaging = UGC duties (report, block, moderation)."),
    (["pubnub"], "PubNub", "PubNub", "messaging", ""),
    (["twilio"], "Twilio", "Twilio", "sms", "US marketing/OTP SMS needs A2P 10DLC or toll-free verification."),
    (["agora"], "Agora", "Agora", "realtime_av", "Collected only if calls are recorded or stored."),
    (["livekit"], "LiveKit", "LiveKit", "realtime_av", "Collected only if calls are recorded or stored."),
    (["sendgrid"], "SendGrid", "Twilio", "email", ""),
    (["=resend"], "Resend", "Resend", "email", ""),
    (["postmark"], "Postmark", "ActiveCampaign", "email", ""),
    (["mailgun"], "Mailgun", "Sinch", "email", ""),
    (["imagepicker", "expocamera", "visioncamera", "camerax", "photopicker"], "Camera / photo picker", "(on device)", "media", "Collected if photos are uploaded."),
    (["cloudinary"], "Cloudinary", "Cloudinary", "media", ""),
    (["uploadthing"], "UploadThing", "UploadThing", "media", ""),
    (["expocontacts", "reactnativecontacts", "fluttercontacts", "contactsservice"], "Contacts access", "(on device)", "contacts", "Uploading contacts needs explicit consent (Apple 5.1.2, Play prominent disclosure)."),
    (["reactnativehealth", "healthkit", "healthconnect", "=health"], "Health data access", "(on device)", "health", "Health data: Apple 5.1.3, Play Health apps policy, US state health-privacy laws."),
]
DATA_OVERRIDE = {"ElevenLabs": ["audio", "user_content"], "Deepgram": ["audio"], "AssemblyAI": ["audio"]}
NOT_SDKS = {("npm", "groq"),  # Sanity's GROQ query package, not the Groq API (that is groq-sdk on npm)
            ("npm", "@braintree/sanitize-url")}  # URL sanitizer used by many libraries, not Braintree payments
# Tests, stories and codemods are not shipped: skip them for launch-hygiene leads.
NOT_SHIPPED = re.compile(r"(^|/)(__tests__|__mocks__|__e2e__|tests?|spec|e2e|fixtures?|storybook|stories|\.jscodeshift|\.storybook)(/|$)"
                         r"|\.(test|spec|stories|e2e)\.[a-z]+$|_test\.go$|(^|/)[^/]*(license|licence|notice|ofl)[^/]*\.(txt|md)$", re.I)
SEED_NAME = re.compile(r"(^|[^a-z])seed(s|ing|er|ers)?([^a-z]|$)|(^|[a-z])Seed(s|ing|er|ers)?([^a-z]|$)")

# Permission key words (iOS usage keys, Expo plugin options) -> data type
KEY_DATA = [("camera", "photos_videos"), ("photo", "photos_videos"), ("microphone", "audio"),
            ("speech", "audio"), ("location", "precise_location"), ("contact", "contacts"),
            ("calendar", "calendar"), ("health", "health"), ("motion", "fitness"),
            ("tracking", "device_id")]

# Android permission -> (data types, note). Notes mark permissions Play restricts or reviewers question.
ANDROID_PERMS = {
    "ACCESS_FINE_LOCATION": (["precise_location"], ""),
    "ACCESS_COARSE_LOCATION": (["coarse_location"], ""),
    "ACCESS_BACKGROUND_LOCATION": (["precise_location"], "Restricted: Play background-location declaration + video; rejected without a core feature."),
    "CAMERA": (["photos_videos"], ""),
    "RECORD_AUDIO": (["audio"], ""),
    "READ_CONTACTS": (["contacts"], "Personal data: needs prominent in-app disclosure and consent."),
    "READ_CALENDAR": (["calendar"], ""),
    "READ_MEDIA_IMAGES": (["photos_videos"], "Play Photo & Video Permissions policy: only for core use; otherwise use the system photo picker."),
    "READ_MEDIA_VIDEO": (["photos_videos"], "Play Photo & Video Permissions policy: only for core use; otherwise use the system photo picker."),
    "READ_EXTERNAL_STORAGE": ([], "Legacy storage permission: on Android 13+ use READ_MEDIA_* or the system photo picker."),
    "MANAGE_EXTERNAL_STORAGE": (["files_docs"], "Restricted: All-files-access declaration; rarely approved."),
    "QUERY_ALL_PACKAGES": (["installed_apps"], "Restricted: needs a declaration; rarely approved."),
    "READ_SMS": (["messages"], "Restricted: SMS/Call Log policy (default handler apps only)."),
    "RECEIVE_SMS": (["messages"], "Restricted: SMS/Call Log policy (default handler apps only)."),
    "SEND_SMS": ([], "Restricted: SMS/Call Log policy (default handler apps only)."),
    "READ_CALL_LOG": ([], "Restricted: SMS/Call Log policy (default handler apps only)."),
    "READ_PHONE_NUMBERS": (["phone"], ""),
    "READ_PHONE_STATE": (["device_id"], "Reviewers ask why; often pulled in by an old SDK."),
    "BODY_SENSORS": (["health"], "Health data: Play Health apps declaration."),
    "ACTIVITY_RECOGNITION": (["fitness"], ""),
    "com.google.android.gms.permission.AD_ID": (["device_id"], "Advertising ID: complete the Play Console Advertising ID declaration."),
    "SYSTEM_ALERT_WINDOW": ([], "Draws over other apps: reviewers ask why."),
    "REQUEST_INSTALL_PACKAGES": ([], "Restricted: only for core app-install features."),
    "USE_FULL_SCREEN_INTENT": ([], "Android 14+: limited to calling and alarm apps."),
    "USE_EXACT_ALARM": ([], "Exact alarm policy: only alarm/calendar apps."),
    "BIND_ACCESSIBILITY_SERVICE": ([], "Restricted: Accessibility API declaration."),
}

# Apple required-reason API categories -> source patterns (Swift/ObjC/C).
RR_APIS = {
    "NSPrivacyAccessedAPICategoryUserDefaults": r"\b(UserDefaults|NSUserDefaults)\b|@AppStorage\b",
    # creationDate/modificationDate only as file attribute keys: as bare words they are common model properties.
    "NSPrivacyAccessedAPICategoryFileTimestamp": r"\b(fileModificationDate|fileCreationDate|contentModificationDateKey|creationDateKey|NSFileCreationDate|NSFileModificationDate|f?getattrlist(bulk|at)?)\b|\[\s*\.(creationDate|modificationDate)\s*\]|\bFileAttributeKey\.(creationDate|modificationDate)\b|\b[fl]?stat(at)?\s*\(",
    "NSPrivacyAccessedAPICategorySystemBootTime": r"\b(systemUptime|mach_absolute_time)\b",
    "NSPrivacyAccessedAPICategoryDiskSpace": r"\b(volume(Available|Total)Capacity\w*Key|systemFreeSize|systemSize)\b|\bf?statv?fs\s*\(",
    "NSPrivacyAccessedAPICategoryActiveKeyboards": r"\bactiveInputModes\b",
}

# Personal data handled in app code: leads only, confirm by reading.
PII = {
    "email": r"\b(e_?mail(_?address)?)\b",
    "phone": r"\b(phone_?(number)?|signInWithOtp|signInWithPhoneNumber|verifyPhoneNumber)\b",
    "name": r"\b(first_?name|last_?name|full_?name|display_?name)\b",
    "date_of_birth": r"\b(birth_?(day|date)|date_?of_?birth|dob)\b",
    "precise_location": r"\b(getCurrentPosition(Async)?|watchPosition(Async)?|CLLocationManager|FusedLocationProviderClient|navigator\.geolocation)\b",
    "photos_videos": r"\b(launchImageLibrary(Async)?|launchCamera(Async)?|PHPickerViewController|UIImagePickerController|PickVisualMedia)\b",
    "contacts": r"\b(CNContactStore|ContactsContract|getContactsAsync)\b",
    "health": r"\b(HKHealthStore|HealthConnectClient)\b",
    "sensitive_info": r"\b(ethnicity|sexual_?orientation|religion|political_?(views|affiliation)|gender_?identity)\b",
    "messages": r"\b(send_?message|chat_?messages?|direct_?messages?)\b",
    "payment_info": r"\b(card_?number|cvc|cvv)\b",
}
SIGNALS = {
    "account_deletion": r"(delete_?account|delete_?my_?account|delete_?user|account_?deletion|auth\.admin\.deleteUser|close_?account)",
    "sdk_identify": r"\b(setUserId|setUserID|setUser|identify|Purchases\.logIn|setExternalUserId)\s*\(",
    "sign_in_with_apple": r"(AppleAuthentication|ASAuthorizationAppleIDProvider|sign_?in_?with_?apple|provider:\s*['\"]apple['\"])",
    "restore_purchases": r"(restorePurchases|restoreCompletedTransactions|AppStore\.sync|restoreTransactions|Purchases\.restore)",
    "report_block": r"(report_?user|report_?content|report_?post|report_?message|block_?user|blocked_?users)",
    "att_prompt": r"(ATTrackingManager|requestTrackingPermissions?(Async)?|requestTrackingAuthorization)",
}
HYGIENE = {
    "test_otp_or_phone": r"(test_otp|testPhoneNumber|test_phone|\+1\s?\(?555\)?[\s-]?\d{3}[\s-]?\d{4}|otp[^\n]{0,40}\b(123456|000000)\b)",
    "placeholder_text": r"lorem ipsum",
}
FREE_MAIL = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "aol.com",
             "proton.me", "protonmail.com", "me.com", "live.com", "msn.com"}
PAGE_WORDS = re.compile(r"privacy|terms|tos\b|eula|legal|delet|child|safety|csae|support|help|contact|guidelines|dmca|copyright", re.I)
URL_RE = re.compile(r"https?://[^\s\"'<>)`\]]+")
EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}\b")
# Imports that bypass package.json (Deno / Supabase Edge Functions, CDN imports)
URL_IMPORT_RE = re.compile(r"""(?:from|import)\s*\(?\s*["'](?:npm:|jsr:|https://esm\.sh/|https://cdn\.skypack\.dev/|https://deno\.land/x/)(@?[\w.\-]+(?:/[\w.\-]+)?)""")
NOT_HOSTS = re.compile(r"^http://(localhost|127\.|10\.|192\.168\.|0\.0\.0\.0|schemas\.|www\.w3\.org|(www\.)?apple\.com|json-schema\.org|ns\.adobe\.com|purl\.org|xmlpull\.org|example\.)", re.I)


@functools.lru_cache(maxsize=1)  # one file at a time; avoids recounting lines from the top for every match
def newlines(text):
    return [m.start() for m in re.finditer("\n", text)]


def line_of(text, pos):
    return bisect.bisect_left(newlines(text), pos) + 1


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def regular_file(path):
    """False for symlinks (may point outside the repo or at /dev/zero) and FIFOs/devices (reads never end)."""
    return os.path.isfile(path) and not os.path.islink(path)


def read(path, limit=MAX_BYTES):
    try:
        if os.path.getsize(path) > limit:
            return None
        with open(path, encoding="utf-8-sig", errors="ignore") as f:
            return f.read()
    except OSError:
        return None


def iter_files(root):
    # .framework/.xcframework: vendored SDK binaries; their PrivacyInfo.xcprivacy is not the app's
    skip_ends = (".xcassets", ".lproj", ".framework", ".xcframework")
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(skip_ends))
        for fn in sorted(filenames):
            full = os.path.join(dirpath, fn)
            if regular_file(full):
                yield full, os.path.relpath(full, root).replace(os.sep, "/")


# ---------- dependency parsers: each returns [(name, version, dev)] ----------

def deps_package_json(text):
    data = json.loads(text)
    out = []
    for key, dev in (("dependencies", False), ("devDependencies", True)):
        for name, ver in (data.get(key) or {}).items():
            out.append((name, str(ver), dev))
    return out


def deps_podfile_lock(text):
    section = text.split("DEPENDENCIES:")[0]
    return [(m.group(1), m.group(2), False) for m in re.finditer(r'^  - "?([^\s("]+) \(([^)]+)\)', section, re.M)]


def deps_package_resolved(text):
    data = json.loads(text)
    pins = data.get("pins") or (data.get("object") or {}).get("pins") or []
    return [(p.get("identity") or p.get("package") or p.get("location", ""), (p.get("state") or {}).get("version") or "", False) for p in pins]


def deps_gradle(text):
    out = [(g + ":" + a, "" if not v or "$" in v else v, False)
           for g, a, v in re.findall(r"""["']([\w.\-]+):([\w.\-]+)(?::([^"'\s]+))?["']""", text)]
    out += [(g + ":" + a, "", False) for g, a in re.findall(r'module\s*=\s*"([\w.\-]+):([\w.\-]+)"', text)]
    out += [(g + ":" + a, "", False) for g, a in re.findall(r'group\s*=\s*"([\w.\-]+)"\s*,\s*name\s*=\s*"([\w.\-]+)"', text)]
    return out


def deps_pubspec(text):
    out, dev, section = [], False, False
    for line in text.splitlines():
        top = re.match(r"^(\w+):", line)
        if top:
            section = top.group(1) in ("dependencies", "dev_dependencies")
            dev = top.group(1) == "dev_dependencies"
            continue
        m = re.match(r"^  ([a-zA-Z0-9_]+):\s*(.*)$", line)
        if section and m and m.group(1) != "flutter":
            out.append((m.group(1), m.group(2).strip(), dev))
    return out


def deps_requirements(text):
    out = []
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", line)
        if m and not line.startswith("-"):
            out.append((m.group(1), m.group(2), False))
    return out


def deps_pyproject(text):
    try:
        import tomllib  # Python 3.11+
    except ImportError:  # shortcut: Python < 3.11 can't read pyproject.toml (scan() notes it); upgrade Python to read it
        raise ValueError("needs Python 3.11+ to read it")
    data = tomllib.loads(text)
    out = [(re.split(r"[\s<>=!~\[;]", d, maxsplit=1)[0], d, False) for d in (data.get("project") or {}).get("dependencies", [])]
    poetry = ((data.get("tool") or {}).get("poetry") or {}).get("dependencies") or {}
    out += [(n, str(v), False) for n, v in poetry.items() if n != "python"]
    return out


DEP_FILES = [
    (lambda n: n == "package.json", "npm", deps_package_json),
    (lambda n: n == "Podfile.lock", "cocoapods", deps_podfile_lock),
    (lambda n: n == "Package.resolved", "swiftpm", deps_package_resolved),
    (lambda n: n.endswith((".gradle", ".gradle.kts")) or n.endswith(".versions.toml"), "gradle", deps_gradle),
    (lambda n: n == "pubspec.yaml", "pub", deps_pubspec),
    (lambda n: re.match(r"requirements.*\.txt$", n) is not None, "pypi", deps_requirements),
    (lambda n: n == "pyproject.toml", "pypi", deps_pyproject),
]


WORD_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|\d+")


def word_starts(name):
    """Offsets in norm(name) where a word begins (after punctuation or a camelCase hump)."""
    starts, pos = set(), 0
    for chunk in re.split(r"[^A-Za-z0-9]+", name):
        for w in WORD_RE.findall(chunk):
            starts.add(pos)
            pos += len(w)
    return starts


def match_sdk(dep_name):
    """Patterns must start on a word boundary: 'react-remove-scroll-bar' is not Rollbar."""
    n = norm(dep_name)
    starts = None
    for patterns, name, vendor, cat, note in SDKS:
        for p in patterns:
            if p.startswith("="):
                if p[1:] == n:
                    return name, vendor, cat, note
                continue
            i = n.find(p)
            if i < 0:
                continue
            starts = word_starts(dep_name) if starts is None else starts
            while i >= 0:
                if i in starts:
                    return name, vendor, cat, note
                i = n.find(p, i + 1)
    return None


def data_for_key(key):
    k = key.lower()
    return sorted({dt for word, dt in KEY_DATA if word in k})


def vague(text):
    """Heuristic for Apple 5.1.1: a usage string must say what the data is used for."""
    t = (text or "").strip()
    low = t.lower()
    generic = r"(needs?|requires?) (access|permission)( to)?|access to|to access|would like( to)?|wants? to|permission to"
    purpose = r"\b(to|so|for|when|lets|used|show|find|scan|share|take|record|send|pick|upload|save)\b"
    if len(t.split()) < 4 or re.fullmatch(r"\$\([^)]*\)", t):
        return True
    return bool(re.search(generic, low)) and not re.search(purpose, re.sub(generic, " ", low))


def new_result(root):
    return {"repo": os.path.abspath(root), "platforms": [], "dependencies": [], "sdks": {},
            "ios_usage_strings": [], "android_permissions": [], "privacy_manifests": [],
            "required_reason_api_usage": {}, "signals": {k: [] for k in SIGNALS},
            "pii_signals": {}, "hygiene": {"seed_files": [], "test_otp_or_phone": [], "placeholder_text": [],
                                          "cleartext_http": [], "free_mail_contacts": [], "ios_config": [],
                                          "android_config": []},
            "public_page_urls": [], "notes": []}


def add_hit(bucket, key, evidence, limit=5):
    lst = bucket.setdefault(key, {"count": 0, "evidence": []})
    lst["count"] += 1
    if len(lst["evidence"]) < limit:
        lst["evidence"].append(evidence)


def scan_plist_dict(info, rel, res):
    for key, val in sorted(info.items()):
        if key.endswith("UsageDescription"):
            res["ios_usage_strings"].append({"key": key, "text": str(val), "file": rel,
                                             "vague": vague(str(val)), "data": data_for_key(key)})
    if "ITSAppUsesNonExemptEncryption" not in info and "usesNonExemptEncryption" not in info:
        res["hygiene"]["ios_config"].append(rel + ": no ITSAppUsesNonExemptEncryption key (export-compliance question on every build; set false if you only use HTTPS/standard crypto)")
    ats = info.get("NSAppTransportSecurity") or {}
    if isinstance(ats, dict) and ats.get("NSAllowsArbitraryLoads"):
        res["hygiene"]["ios_config"].append(rel + ": NSAllowsArbitraryLoads = true (App Review asks for a justification)")


def manifest_summary(data, rel):
    collected = [d.get("NSPrivacyCollectedDataType", "") for d in data.get("NSPrivacyCollectedDataTypes", []) or []]
    apis = {d.get("NSPrivacyAccessedAPIType", ""): d.get("NSPrivacyAccessedAPITypeReasons", [])
            for d in data.get("NSPrivacyAccessedAPITypes", []) or []}
    return {"file": rel, "tracking": bool(data.get("NSPrivacyTracking")),
            "tracking_domains": data.get("NSPrivacyTrackingDomains", []) or [],
            "collected": collected, "accessed_apis": apis,
            "collected_detail": data.get("NSPrivacyCollectedDataTypes", []) or []}


def scan_expo(data, rel, res):
    cfg = data.get("expo", data)
    if not isinstance(cfg, dict):
        return
    ios, android = cfg.get("ios") or {}, cfg.get("android") or {}
    if ios or android or "plugins" in cfg:
        res["platforms"] += ["ios", "android"]
    info = dict(ios.get("infoPlist") or {})
    if (ios.get("config") or {}).get("usesNonExemptEncryption") is not None:
        info["usesNonExemptEncryption"] = ios["config"]["usesNonExemptEncryption"]
    if ios:
        scan_plist_dict(info, rel + " (expo.ios.infoPlist)", res)
    if ios.get("privacyManifests"):
        res["privacy_manifests"].append(manifest_summary(ios["privacyManifests"], rel + " (expo.ios.privacyManifests)"))
    for perm in android.get("permissions") or []:
        res["android_permissions"].append(perm_entry(perm, rel))
    for plugin in cfg.get("plugins") or []:
        if isinstance(plugin, list) and len(plugin) > 1 and isinstance(plugin[1], dict):
            for k, v in plugin[1].items():
                if "permission" in k.lower() and isinstance(v, str):
                    res["ios_usage_strings"].append({"key": plugin[0] + ": " + k, "text": v, "file": rel,
                                                     "vague": vague(v), "data": data_for_key(k)})


def perm_entry(perm, evidence):
    short = perm.split(".")[-1] if perm.startswith("android.permission.") else perm
    data, note = ANDROID_PERMS.get(short, ([], ""))
    if short.startswith("FOREGROUND_SERVICE_"):
        note = "Android 14+: declare this foreground service type in Play Console (with a video)."
    return {"permission": short, "evidence": evidence, "data": data, "note": note}


def scan(root, deps_only=False):
    """deps_only: parse dependency files and skip reading code (what license_audit needs)."""
    if not os.path.isdir(root):
        raise SystemExit("error: not a directory: " + root)
    res = new_result(root)
    deps, seen_emails = {}, set()
    for full, rel in iter_files(root):
        name = os.path.basename(full)
        ext = os.path.splitext(name)[1].lower()
        # platform markers
        if name == "pubspec.yaml":
            res["platforms"].append("flutter")
        if name in ("Podfile", "Package.swift") or ext == ".swift" or ".xcodeproj/" in rel:
            res["platforms"].append("ios")
        if name == "AndroidManifest.xml" or ext == ".kt":
            res["platforms"].append("android")
        shipped = not NOT_SHIPPED.search(rel.replace(os.sep, "/"))
        if shipped and SEED_NAME.search(name) and ext in CODE_EXT | {".json", ".csv", ".yaml", ".yml"}:
            res["hygiene"]["seed_files"].append(rel)
        # dependencies
        for test, eco, parser in DEP_FILES:
            if test(name):
                text = read(full, 50_000_000)  # lockfiles are often several MB
                try:
                    for dname, ver, dev in parser(text or ""):
                        key = (eco, dname)
                        if key not in deps or not deps[key]["version"]:
                            deps[key] = {"ecosystem": eco, "name": dname, "version": ver, "dev": dev, "file": rel}
                except (ValueError, KeyError, AttributeError) as e:
                    res["notes"].append("could not parse %s: %s" % (rel, e))
        if deps_only:
            continue
        if name == "Info.plist" or name == "PrivacyInfo.xcprivacy":
            try:
                with open(full, "rb") as f:
                    data = plistlib.load(f)
                if name == "Info.plist":
                    scan_plist_dict(data, rel, res)
                else:
                    res["privacy_manifests"].append(manifest_summary(data, rel))
            except Exception as e:  # malformed or templated plist
                res["notes"].append("could not parse %s: %s" % (rel, e))
            continue
        if name == "project.pbxproj":  # Xcode 13+ keeps usage strings in build settings, often with no Info.plist
            keys = dict(re.findall(r'INFOPLIST_KEY_(NS\w+UsageDescription) = "?([^";\n]*)', read(full) or ""))
            for k, v in sorted(keys.items()):
                res["ios_usage_strings"].append({"key": k, "text": v, "file": rel, "vague": vague(v), "data": data_for_key(k)})
        if name in ("app.json", "app.config.json"):
            try:
                scan_expo(json.loads(read(full) or "{}"), rel, res)
            except (ValueError, AttributeError) as e:  # also i18n files that happen to be named app.json
                res["notes"].append("could not parse %s: %s" % (rel, e))
        if name in ("app.config.js", "app.config.ts"):
            res["notes"].append(rel + " is dynamic config: read it by hand for infoPlist, permissions and privacyManifests"
                                " (usage strings below were read from it best-effort).")
            js = read(full) or ""
            for m in re.finditer(r"""\b['"]?(NS\w+UsageDescription)['"]?\s*:\s*(['"`])((?:(?!\2).)*)\2""", js, re.S):
                k, v = m.group(1), m.group(3)
                res["ios_usage_strings"].append({"key": k, "text": v, "file": "%s:%d" % (rel, line_of(js, m.start())),
                                                 "vague": vague(v), "data": data_for_key(k)})
        if name in LOCKFILES or (ext not in CODE_EXT and ext not in CONFIG_EXT):
            continue
        text = read(full)
        if not text:
            continue
        if name == "AndroidManifest.xml" and "/src/debug/" not in "/" + rel:  # debug build type: not in the release app
            xml = re.sub(r"(?s)<!--.*?-->", lambda c: "\n" * c.group(0).count("\n"), text)  # keeps line numbers
            for m in re.finditer(r'<uses-permission(?:-sdk-23)?\b[^>]*?android:name="([^"]+)"[^>]*>', xml):
                if 'tools:node="remove"' in m.group(0):
                    continue  # the app removes this permission (often one an SDK merges in)
                res["android_permissions"].append(perm_entry(m.group(1), "%s:%d" % (rel, line_of(xml, m.start()))))
            m = re.search(r'android:usesCleartextTraffic="true"', xml)
            if m:
                res["hygiene"]["android_config"].append("%s:%d usesCleartextTraffic=true" % (rel, line_of(xml, m.start())))
        if ext in (".gradle", ".kts"):
            m = re.search(r"targetSdk(?:Version)?\s*[=(]?\s*(\d+)", text)
            if m:
                res["hygiene"]["android_config"].append("%s:%d targetSdk %s (check Play's current minimum)" % (rel, line_of(text, m.start()), m.group(1)))
        if ext in CODE_EXT:
            if ext in APPLE_EXT:
                for cat, pat in RR_APIS.items():
                    for m in re.finditer(pat, text):
                        add_hit(res["required_reason_api_usage"], cat, "%s:%d %s" % (rel, line_of(text, m.start()), m.group(0).strip()), 3)
            for dt, pat in PII.items():
                for m in re.finditer(pat, text, re.I):
                    add_hit(res["pii_signals"], dt, "%s:%d" % (rel, line_of(text, m.start())), 3)
            for m in URL_IMPORT_RE.finditer(text):
                dname = m.group(1)
                deps.setdefault(("url-import", dname), {"ecosystem": "url-import", "name": dname, "version": "", "dev": False,
                                                        "file": "%s:%d" % (rel, line_of(text, m.start()))})
            for sig, pat in SIGNALS.items():
                for m in re.finditer(pat, text, re.I):
                    ev = "%s:%d %s" % (rel, line_of(text, m.start()), m.group(0))
                    if len(res["signals"][sig]) < 5 and ev not in res["signals"][sig]:
                        res["signals"][sig].append(ev)
        for key, pat in HYGIENE.items():
            for m in (re.finditer(pat, text, re.I) if shipped else ()):
                if len(res["hygiene"][key]) < 10:
                    res["hygiene"][key].append("%s:%d %s" % (rel, line_of(text, m.start()), m.group(0)[:60]))
        if name.endswith(".md") and not re.search(r"privacy|terms|policy|legal", name, re.I):
            continue  # docs: skip URL/email harvesting except legal pages
        for m in URL_RE.finditer(text):
            url = redact_url(m.group(0).rstrip(".,;"))
            if shipped and url.startswith("http://") and not NOT_HOSTS.match(url) and len(res["hygiene"]["cleartext_http"]) < 10:
                res["hygiene"]["cleartext_http"].append("%s:%d %s" % (rel, line_of(text, m.start()), url))
            if PAGE_WORDS.search(url.split("//", 1)[-1]) and url not in res["public_page_urls"]:
                res["public_page_urls"].append(url)
            host = url.split("//", 1)[-1].split("/", 1)[0].split("@")[-1].lower()
            if host.startswith(("api.", "api2.", "us.i.", "eu.i.", "generativelanguage.")) and match_sdk(host) and ext in CODE_EXT:
                deps.setdefault(("api-call", host), {"ecosystem": "api-call", "name": host, "version": "", "dev": False,
                                                     "file": "%s:%d" % (rel, line_of(text, m.start()))})
        for m in EMAIL_RE.finditer(text):
            addr = m.group(0)
            domain = addr.split("@")[1].lower()
            if domain.split(".")[-1] in ("png", "jpg", "jpeg", "gif", "svg", "webp", "pdf") or domain.startswith("example."):
                continue
            if addr in seen_emails:
                continue
            seen_emails.add(addr)
            if domain in FREE_MAIL and len(res["hygiene"]["free_mail_contacts"]) < 10:  # SQL dumps hold users' emails
                res["hygiene"]["free_mail_contacts"].append("%s:%d %s" % (rel, line_of(text, m.start()), mask_email(addr)))
    res["dependencies"] = sorted(deps.values(), key=lambda d: (d["ecosystem"], d["name"]))
    finish(res)
    return res


SECRET_QUERY = re.compile(r"(?i)([?&](?:[\w.\-]*(?:token|key|secret|password|passwd|pwd|sig|signature|auth|"
                          r"session|credential|code)[\w.\-]*)=)[^&#\s\"'<>]*")


def redact_url(url):
    """Never print credentials found in a URL: user:password@ and secret-looking query values are masked."""
    url = re.sub(r"^([a-z][\w+.\-]*://)[^/@\s]+@", r"\1***@", url, flags=re.I)
    return SECRET_QUERY.sub(r"\1***", url)


def mask_email(addr):
    """jane.doe@gmail.com -> j***@gmail.com (enough to find it, without printing someone's address)."""
    local, _, domain = addr.partition("@")
    return (local[:1] + "***@" + domain) if local else addr


def finish(res):
    names = {d["name"] for d in res["dependencies"]}
    if "react-native" in names:
        res["platforms"] += ["react-native", "ios", "android"]
    if "expo" in names:
        res["platforms"].append("expo")
    if names & {"next", "react-dom", "vue", "nuxt", "svelte", "@sveltejs/kit", "@angular/core", "vite", "astro"}:
        res["platforms"].append("web")
    if any(d["ecosystem"] == "pypi" for d in res["dependencies"]) or names & {"express", "fastify", "hono", "@nestjs/core"}:
        res["platforms"].append("backend")
    res["platforms"] = sorted(set(res["platforms"]))
    for d in res["dependencies"]:
        # dev-only tools (sentry-cli, datadog-ci) do not ship in the app
        hit = match_sdk(d["name"]) if (d["ecosystem"], d["name"]) not in NOT_SDKS and not d["dev"] else None
        if hit:
            name, vendor, cat, note = hit
            sdk = res["sdks"].setdefault(name, {"name": name, "vendor": vendor, "category": cat, "note": note, "evidence": []})
            ev = "%s (%s)" % (d["file"], d["name"])
            if ev not in sdk["evidence"] and len(sdk["evidence"]) < 4:
                sdk["evidence"].append(ev)
    res["inventory"] = build_inventory(res)
    if {"react-native", "flutter"} & set(res["platforms"]):
        res["notes"].append("Cross-platform app: required-reason APIs are also used inside the framework and native plugins. "
                            "Check the Xcode privacy report (Product > Archive > Generate Privacy Report) and each pod's PrivacyInfo.xcprivacy.")


def build_inventory(res):
    inv = {}

    def add(dt, kind, what, evidence, apple_p="App Functionality", play_p="App functionality", tracking=False, shared=False, first_party=True):
        label, key, play = DATA_TYPES[dt]
        e = inv.setdefault(dt, {"apple_label": label, "manifest_key": "NSPrivacyCollectedDataType" + key, "play": play,
                                "sources": [], "apple_purposes": [], "play_purposes": [], "tracking": False,
                                "shared": False, "first_party": False, "confirmed": False})
        e["sources"].append({"kind": kind, "what": what, "evidence": evidence})
        e["apple_purposes"] = sorted(set(e["apple_purposes"]) | {apple_p})
        e["play_purposes"] = sorted(set(e["play_purposes"]) | {play_p})
        e["tracking"] = e["tracking"] or tracking
        e["shared"] = e["shared"] or shared
        e["first_party"] = e["first_party"] or first_party
        e["confirmed"] = e["confirmed"] or kind != "code"

    for sdk in res["sdks"].values():
        data, ap, pp, shared = CATEGORY[sdk["category"]]
        for dt in DATA_OVERRIDE.get(sdk["name"], data):
            add(dt, "sdk", sdk["name"], sdk["evidence"][0], ap, pp, sdk["category"] == "ads_attribution", shared,
                sdk["category"] not in SDK_OWN)
    for u in res["ios_usage_strings"]:
        for dt in u["data"]:
            add(dt, "permission", u["key"], u["file"], tracking="tracking" in u["key"].lower())
    for p in res["android_permissions"]:
        for dt in p["data"]:
            add(dt, "permission", p["permission"], p["evidence"], tracking=p["permission"].endswith("AD_ID"))
    for dt, hit in res["pii_signals"].items():
        add(dt, "code", "code references", hit["evidence"][0])
    return inv


# ---------- markdown ----------

def md_table(headers, rows):
    if not rows:
        return "_None found._\n"
    esc = lambda c: str(c).replace("|", "\\|").replace("\n", " ")
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def render(res):
    h = res["hygiene"]
    out = ["# App scan: " + os.path.basename(res["repo"].rstrip("/")), "",
           "Platforms: " + (", ".join(res["platforms"]) or "unknown") +
           " | Dependencies parsed: %d | Known SDKs: %d" % (len(res["dependencies"]), len(res["sdks"])), "",
           "Leads, not verdicts: confirm each by reading the cited file.", "",
           "## Data inventory (code, permissions, SDKs)", ""]
    rows = []
    for dt, e in sorted(res["inventory"].items()):
        srcs = "; ".join("%s (%s)" % (s["what"], s["evidence"]) for s in e["sources"][:3])
        rows.append([dt + ("" if e["confirmed"] else " (possible)"), e["apple_label"], e["play"],
                     "yes" if e["tracking"] else "no", srcs])
    out.append(md_table(["Data", "App Store label", "Play Data safety", "Tracking", "Evidence"], rows))
    out += ["## Third-party SDKs", ""]
    out.append(md_table(["SDK", "Vendor", "Category", "Evidence", "Note"],
                        [[s["name"], s["vendor"], s["category"], ", ".join(s["evidence"]), s["note"]] for s in res["sdks"].values()]))
    out += ["## iOS permission strings", ""]
    out.append(md_table(["Key", "Text", "File", "Flag"],
                        [[u["key"], u["text"], u["file"], "VAGUE: say what it is used for" if u["vague"] else ""] for u in res["ios_usage_strings"]]))
    out += ["## Android permissions", ""]
    out.append(md_table(["Permission", "Evidence", "Note"], [[p["permission"], p["evidence"], p["note"]] for p in res["android_permissions"]]))
    out += ["## Privacy manifest and required-reason APIs (iOS)", ""]
    if "ios" not in res["platforms"]:
        out.append("- Not an iOS project.")
    elif res["privacy_manifests"]:
        for m in res["privacy_manifests"]:
            out.append("- `%s`: tracking=%s, collected=%d types, APIs=%s" % (
                m["file"], m["tracking"], len(m["collected"]), ", ".join(k.replace("NSPrivacyAccessedAPICategory", "") for k in m["accessed_apis"]) or "none"))
    else:
        out.append("- No PrivacyInfo.xcprivacy (or expo ios.privacyManifests) found.")
    declared = {k for m in res["privacy_manifests"] for k in m["accessed_apis"]}
    for cat, hit in sorted(res["required_reason_api_usage"].items()):
        out.append("- %s used (%d hits, e.g. %s): %s" % (cat.replace("NSPrivacyAccessedAPICategory", ""), hit["count"],
                                                        hit["evidence"][0], "declared" if cat in declared else "NOT DECLARED"))
    out += ["", "## Feature signals", ""]
    labels = {"account_deletion": "Account deletion code", "sdk_identify": "SDK user identify calls (data becomes linked)",
              "sign_in_with_apple": "Sign in with Apple", "restore_purchases": "Restore purchases",
              "report_block": "Report / block users", "att_prompt": "App Tracking Transparency prompt"}
    for k, label in labels.items():
        v = res["signals"][k]
        out.append("- %s: %s" % (label, "; ".join(v[:3]) if v else "not found"))
    out += ["", "## Launch hygiene", ""]
    hy = [("Seed / fake data files", h["seed_files"]), ("Test OTP codes or 555 phone numbers", h["test_otp_or_phone"]),
          ("Placeholder text", h["placeholder_text"]), ("http:// (cleartext) URLs", h["cleartext_http"]),
          ("Support contacts on free-mail domains", h["free_mail_contacts"]), ("iOS config", h["ios_config"]),
          ("Android config", h["android_config"])]
    for label, v in hy:
        out.append("- %s: %s" % (label, "; ".join(v[:5]) if v else "none found"))
    out += ["", "## Public pages linked from the code", ""]
    out += ["- " + u for u in res["public_page_urls"][:20]] or ["- none found"]
    if res["notes"]:
        out += ["", "## Notes", ""] + ["- " + n for n in res["notes"]]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("repo", help="path to the app's repository")
    ap.add_argument("--json", action="store_true", help="print JSON instead of markdown")
    args = ap.parse_args(argv)
    res = scan(args.repo)
    print(json.dumps(res, indent=2) if args.json else render(res))


if __name__ == "__main__":
    for _s in (sys.stdout, sys.stderr):  # Windows pipes default to cp1252, which can't print emoji
        if hasattr(_s, "reconfigure"):
            _s.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
