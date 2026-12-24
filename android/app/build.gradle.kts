plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
    alias(libs.plugins.kotlin.serialization)
}

val apiUrl = providers.gradleProperty("finodeApiUrl").get()

/** The web app's icon sets, copied into the assets so the app draws the same marks from their one source. */
abstract class CopyIcons : DefaultTask() {
    @get:InputFiles
    abstract val icons: ConfigurableFileCollection

    @get:OutputDirectory
    abstract val outputDir: DirectoryProperty

    @TaskAction
    fun copy() {
        val out = outputDir.get().asFile
        out.mkdirs()
        icons.forEach { it.copyTo(out.resolve(it.name), overwrite = true) }
    }
}

val copyIcons = tasks.register<CopyIcons>("copyIcons") {
    icons.from(
        rootProject.file("../frontend/src/components/icons.json"),
        rootProject.file("../frontend/src/components/category-icons.json"),
    )
}

androidComponents {
    onVariants { variant ->
        variant.sources.assets?.addGeneratedSourceDirectory(copyIcons, CopyIcons::outputDir)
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
        versionCode = 1
        versionName = "0.1.0"
        buildConfigField("String", "API_URL", "\"$apiUrl\"")
    }

    buildTypes {
        release {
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

    testOptions {
        // TitleGapTest draws pages, which read the app's own resources and icons.
        unitTests.isIncludeAndroidResources = true
        unitTests.all {
            // Say in the log what was expected and what came.
            it.testLogging.showStandardStreams = true // TEMPORARY: the pictures in the log
            it.testLogging.exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL
            // The cases the web app and the server are held to: the Android app's formatting answers the same.
            it.systemProperty("finode.formatCases", rootProject.file("../backend/tests/format_cases.json").absolutePath)
            // Books, and the server's own answer for every page on them.
            it.systemProperty("finode.worked", rootProject.file("../backend/tests/worked").absolutePath)
        }
    }
}

dependencies {
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.ui)
    implementation(libs.compose.material3)
    implementation(libs.compose.ui.tooling.preview)
    implementation(libs.activity.compose)
    implementation(libs.biometric)
    implementation(libs.work)
    implementation(libs.okhttp)
    implementation(libs.serialization.json)
    implementation(libs.coroutines.android)
    debugImplementation(libs.compose.ui.tooling)

    testImplementation(platform(libs.compose.bom))
    testImplementation(libs.compose.ui.test)
    testImplementation(libs.junit)
    testImplementation(libs.robolectric)
    testImplementation(libs.serialization.json)
}
