// The finode Android app: Kotlin and Jetpack Compose, on its own (it shares no code with the web or iOS apps; only the
// JSON API under /api). Versions live in gradle/libs.versions.toml.
plugins {
    alias(libs.plugins.android.application) apply false
    alias(libs.plugins.kotlin.compose) apply false
    alias(libs.plugins.kotlin.serialization) apply false
}
