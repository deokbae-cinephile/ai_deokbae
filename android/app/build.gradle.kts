plugins { id("com.android.application") }

// 접속 주소는 내 tailnet의 것이라 저장소에 적지 않고 빌드할 때 넘긴다 (scripts/deokbae apk)
val url = providers.gradleProperty("deokbae.url").getOrElse("http://localhost:8790")

android {
    namespace = "io.github.deokbae"
    compileSdk = 36
    defaultConfig {
        applicationId = "io.github.deokbae"
        minSdk = 31
        targetSdk = 36
        versionCode = 5
        versionName = "0.3.0"
        buildConfigField("String", "URL", "\"$url\"")
    }
    buildFeatures { buildConfig = true }
    lint { warningsAsErrors = true; disable += listOf("GradleDependency", "AndroidGradlePluginVersion", "OldTargetApi", "Overdraw") }
}

dependencies { testImplementation("junit:junit:4.13.2") }
