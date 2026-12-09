plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

val appVersion = (project.findProperty("appVersion") as String?) ?: "1.0.0"
val appCode = ((project.findProperty("appCode") as String?) ?: "1").toInt()
// بصمة SHA-256 لشهادة توقيع التطبيق الرسمية؛ يتحقق التطبيق منها عند التشغيل (منع النسخ المعدّلة/المعاد توقيعها)
val expectedCert = "0000000000000000000000000000000000000000000000000000000000000000"

android {
    namespace = "com.ozhr.mobile"
    compileSdk = 34
    defaultConfig {
        applicationId = "com.ozhr.mobile"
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
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}
