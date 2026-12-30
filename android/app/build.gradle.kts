import org.gradle.testing.jacoco.plugins.JacocoTaskExtension

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

val apiUrl = providers.gradleProperty("finodeApiUrl").get()

// The key that signs what goes to Google Play, from ~/.gradle/gradle.properties or the command line, never from the
// repository (README.md, "A build for Google Play"). Without it a release is built unsigned.
val keyFile = providers.gradleProperty("finodeKeyFile").orNull

/** The web app's icon sets, copied into the assets so the app draws the same marks from their one source. */
abstract class CopyShared : DefaultTask() {
    @get:InputFiles
    abstract val files: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun copy() {
        val out = outputDir.get().asFile
        out.mkdirs()
        files.forEach { it.copyTo(out.resolve(it.name), overwrite = true) }
    }
}

val copyShared = tasks.register<CopyShared>("copyShared") {
    files.from(
        rootProject.file("../shared/icons/icons.json"),
        rootProject.file("../shared/icons/category-icons.json"),
        rootProject.file("../shared/currencies.json"),
    )
}

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(copyShared, CopyShared::outputDir)
    }
}

android {
    namespace = "app.finode"
    // Compose (BOM 2026.12.00) needs API 37.1 to compile against.
    compileSdk {
        version = release(37) { minorApiLevel = 1 }
    }

    defaultConfig {
        // The id the store knows the app by: it can never change once the app is published.
        applicationId = "app.finode"
        minSdk = 26
        targetSdk = 36
        // Google Play wants a higher one on every upload: -PfinodeVersionCode=2.
        versionCode = providers.gradleProperty("finodeVersionCode").getOrElse("1").toInt()
        versionName = "1.0.0"
        buildConfigField("String", "API_URL", "\"$apiUrl\"")
    }

    signingConfigs {
        if (keyFile != null) {
            create("play") {
                storeFile = file(keyFile)
                storePassword = providers.gradleProperty("finodeKeyFilePassword").get()
                keyAlias = providers.gradleProperty("finodeKeyAlias").get()
                keyPassword = providers.gradleProperty("finodeKeyPassword").get()
            }
        }
    }

    buildTypes {
        // An app of its own, finode Dev (its name, icon and shortcuts are in src/debug/res), beside the one from Google
        // Play: neither opens the other's books.
        debug {
            applicationIdSuffix = ".dev"
            // What the unit tests run (scripts/phone_coverage.py reads it): createDebugUnitTestCoverageReport.
            enableUnitTestCoverage = true
        }
        release {
            signingConfig = signingConfigs.findByName("play")
            isMinifyEnabled = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
        }
    }

    buildFeatures {
        compose = true
        buildConfig = true
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    testCoverage {
        jacocoVersion = "0.8.14"
    }

    testOptions {
        // TitleGapTest draws pages, which read the app's own resources and icons.
        unitTests.isIncludeAndroidResources = true
        unitTests.all {
            // Robolectric loads the app's classes itself, without a place on disk: counted all the same.
            it.extensions.findByType<JacocoTaskExtension>()?.apply {
                isIncludeNoLocationClasses = true
                excludes = listOf("jdk.internal.*")
            }
            // Say in the log what was expected and what came.
            it.testLogging.exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
            // The cases the web app and the server are held to: the Android app's formatting answers the same.
            it.systemProperty("finode.formatCases", rootProject.file("../shared/examples/format_cases.json").absolutePath)
            // Books, and the server's own answer for every page on them.
            it.systemProperty("finode.worked", rootProject.file("../shared/examples/worked").absolutePath)
        }
    }
}

// A build for the store that talks to the emulator's localhost: stopped here rather than found by a reviewer.
val checkReleaseAddress = tasks.register("checkReleaseAddress") {
    val address = apiUrl
    doLast {
        if (!address.startsWith("https://")) {
            throw GradleException("A release needs the server's https address: -PfinodeApiUrl=https://… (see android/README.md)")
        }
    }
}
tasks.configureEach { if (name == "preReleaseBuild") dependsOn(checkReleaseAddress) }

dependencies {
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.material3)
    implementation(libs.compose.ui.tooling.preview)
    implementation(libs.activity.compose)
    implementation(libs.navigation3.runtime)
    implementation(libs.navigation3.ui)
    implementation(libs.biometric)
    implementation(libs.work)
    implementation(libs.okhttp)
    implementation(libs.serialization.json)
    implementation(libs.coroutines.android)
    debugImplementation(libs.compose.ui.tooling)

    testImplementation(platform(libs.compose.bom))
    testImplementation(libs.compose.ui.test)
    testImplementation(libs.junit)
    testImplementation(libs.mockwebserver)
    testImplementation(libs.robolectric)
    testImplementation(libs.serialization.json)
    testImplementation(libs.work.testing)
}
