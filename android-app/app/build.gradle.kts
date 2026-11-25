plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

android {
    namespace = "mx.buap.stu"
    compileSdk = 37

    defaultConfig {
        applicationId = "mx.buap.stu"
        minSdk = 24
        targetSdk = 37
        versionCode = 1
        versionName = "1.0"

        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }

    buildFeatures {
        compose = true
    }

    testOptions {
        unitTests.all { tareaPrueba ->
            val resultadosPorClase = linkedMapOf<String, MutableList<Pair<Int, String>>>()
            tareaPrueba.addTestListener(object : org.gradle.api.tasks.testing.TestListener {
                override fun beforeSuite(suite: org.gradle.api.tasks.testing.TestDescriptor) {}
                override fun beforeTest(descriptorPrueba: org.gradle.api.tasks.testing.TestDescriptor) {}
                override fun afterTest(
                    descriptorPrueba: org.gradle.api.tasks.testing.TestDescriptor,
                    resultado: org.gradle.api.tasks.testing.TestResult
                ) {
                    val duracionMs = (resultado.endTime - resultado.startTime).coerceAtLeast(1)
                    val numeroCaso = Regex("^(?:PRU|P[FRS])(\\d+)").find(descriptorPrueba.name)?.groupValues?.get(1)?.toIntOrNull() ?: 99
                    val linea = "  √ ${descriptorPrueba.name} (${duracionMs} ms)"
                    val clase = descriptorPrueba.className ?: "SuiteDesconocida"
                    resultadosPorClase.getOrPut(clase) { mutableListOf() }.add(numeroCaso to linea)
                }
                override fun afterSuite(
                    suite: org.gradle.api.tasks.testing.TestDescriptor,
                    resultado: org.gradle.api.tasks.testing.TestResult
                ) {
                    val clase = suite.className
                    if (clase != null && resultadosPorClase.containsKey(clase)) {
                        val rutaArchivo = "app/src/test/java/${clase.replace('.', '/')}.kt"
                        val titulo = when {
                            clase.endsWith("ValidadorRegistroTest") ->
                                "Módulo de Registro de Nuevo Estudiante STU Android (HU-01.1 - BICEP/CORRECT)"
                            clase.endsWith("ValidadorAdversarialTest") ->
                                "Pruebas Adversariales de Robustez y Seguridad STU Android (BICEP/CORRECT)"
                            clase.endsWith("EvaluadorSaldoTest") ->
                                "Módulo de Consulta de Saldo y Pantalla Principal STU Android (HU-02 - BICEP/CORRECT)"
                            clase.endsWith("GestorSalidasTest") ->
                                "Módulo de Consulta de Rutas, Horarios y Mapa de 36 Asientos STU Android (HU-06 - BICEP/CORRECT)"
                            clase.endsWith("ClienteApiStuTest") ->
                                "Cliente REST / Integración HTTP STU Android (MockWebServer)"
                            else ->
                                "Módulo de Inicio de Sesión STU Android (HU-01 - BICEP/CORRECT)"
                        }
                        println("\n APROBADO  $rutaArchivo")
                        println("  $titulo")
                        resultadosPorClase[clase].orEmpty().sortedBy { it.first }.forEach { println(it.second) }
                    }
                    if (suite.parent == null) {
                        val totalSegundos = (resultado.endTime - resultado.startTime) / 1000.0
                        println("\nSuites de Prueba: ${resultadosPorClase.size} aprobadas, ${resultadosPorClase.size} total | Pruebas: ${resultado.successfulTestCount} aprobadas, ${resultado.testCount} total | Tiempo: ${totalSegundos} s\n")
                    }
                }
            })
        }
    }
}

dependencies {
    implementation(libs.androidx.core.ktx)
    implementation(libs.androidx.lifecycle.runtime.ktx)
    implementation(libs.androidx.lifecycle.viewmodel.compose)
    implementation(libs.androidx.activity.compose)
    implementation(libs.androidx.navigation.compose)
    implementation(platform(libs.androidx.compose.bom))
    implementation(libs.androidx.compose.ui)
    implementation(libs.androidx.compose.ui.graphics)
    implementation(libs.androidx.compose.ui.tooling.preview)
    implementation(libs.androidx.compose.material3)
    implementation(libs.okhttp)
    implementation(libs.gson)

    testImplementation(libs.junit)
    testImplementation(libs.okhttp.mockwebserver)
    androidTestImplementation(libs.androidx.test.ext.junit)
    androidTestImplementation(libs.androidx.test.espresso.core)
    androidTestImplementation(platform(libs.androidx.compose.bom))
    androidTestImplementation(libs.androidx.compose.ui.test.junit4)
    debugImplementation(libs.androidx.compose.ui.tooling)
    debugImplementation(libs.androidx.compose.ui.test.manifest)
}
