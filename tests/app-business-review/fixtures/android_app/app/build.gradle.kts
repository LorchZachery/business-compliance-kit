android {
    namespace = "com.example.myapp"
    defaultConfig {
        targetSdk = 34
    }
}
dependencies {
    implementation("com.google.firebase:firebase-crashlytics:18.6.0")
    implementation(libs.play.services.ads)
}
