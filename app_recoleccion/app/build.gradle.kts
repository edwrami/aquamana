import java.util.Properties

plugins {
    id("com.android.application")
}

val host: String = (project.findProperty("recoleccionHost") as String?) ?: "CAMBIAR.up.railway.app"
val firma = Properties().apply {
    val f = rootProject.file("firma.properties")  // fuera de git: ruta y claves del almacén de firma
    if (f.exists()) f.inputStream().use { load(it) }
}

android {
    namespace = "co.aquamana.recolectores"
    compileSdk = 35

    defaultConfig {
        applicationId = "co.aquamana.recolectores"
        minSdk = 21
        targetSdk = 35
        versionCode = 2
        versionName = "1.1"
        buildConfigField("String", "BASE_URL", "\"https://$host\"")
        manifestPlaceholders["hostName"] = host
        manifestPlaceholders["defaultUrl"] = "https://$host/vehiculos/mapa/"
        resValue("string", "asset_statements",
            "[{\\\"relation\\\": [\\\"delegate_permission/common.handle_all_urls\\\"], " +
            "\\\"target\\\": {\\\"namespace\\\": \\\"web\\\", \\\"site\\\": \\\"https://$host\\\"}}]")
    }

    signingConfigs {
        create("release") {
            if (firma.isNotEmpty()) {
                storeFile = file(firma.getProperty("storeFile"))
                storePassword = firma.getProperty("storePassword")
                keyAlias = firma.getProperty("keyAlias")
                keyPassword = firma.getProperty("keyPassword")
            }
        }
    }
    buildTypes {
        release {
            isMinifyEnabled = false
            if (firma.isNotEmpty()) signingConfig = signingConfigs.getByName("release")
        }
    }
    buildFeatures { buildConfig = true }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

dependencies {
    implementation("com.google.androidbrowserhelper:androidbrowserhelper:2.5.0")
}
