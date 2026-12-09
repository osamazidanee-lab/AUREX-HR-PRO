plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// نسخة منفصلة عن app:appVersion/appCode (تطبيق المدير) حتى لا يتأثر أحد التطبيقين بتمرير نُسخة الآخر بنفس أمر gradle.
val appVersion = (project.findProperty("checkinVersion") as String?) ?: "1.1.0"
val appCode = ((project.findProperty("checkinCode") as String?) ?: "2").toInt()
// بصمة SHA-256 لشهادة توقيع التطبيقات الرسمية (نفس مفتاح التوقيع المستعمل بتطبيق المدير release.p12)
val expectedCert = "25c39549d32b78cac18539f24be7e8dd953d27fa145b9afc6a94e4f9032fbbcb"

android {
    namespace = "com.ozhr.checkin"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.ozhr.checkin"
        minSdk = 26
        targetSdk = 34
        versionCode = appCode
        versionName = appVersion
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        buildConfigField("String", "EXPECTED_CERT", "\"$expectedCert\"")
    }
    signingConfigs {
        // نسخ التجربة: مفتاح ثابت يمرَّر من البناء، حتى يُثبَّت التحديث فوق النسخة السابقة
        System.getenv("OZ_DEBUG_KS")?.let { ks -> getByName("debug") { storeFile = file(ks); storePassword = "android"; keyAlias = "androiddebugkey"; keyPassword = "android" } }
        create("release") {
            storeFile = file(System.getenv("OZ_KEYSTORE") ?: "../release.p12")
            storePassword = System.getenv("OZ_STORE_PASS") ?: ""
            keyAlias = "ozhr"
            keyPassword = System.getenv("OZ_STORE_PASS") ?: ""
        }
    }
    buildTypes {
        debug { applicationIdSuffix = ".preview" }
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.getByName("release")
        }
    }
    buildFeatures { buildConfig = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    androidTestImplementation("androidx.test:runner:1.5.2")
    androidTestImplementation("androidx.test.ext:junit:1.1.5")
    androidTestImplementation("androidx.test.uiautomator:uiautomator:2.3.0")
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.6.1")
    implementation("androidx.biometric:biometric:1.1.0")
    implementation("androidx.work:work-runtime-ktx:2.9.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}
